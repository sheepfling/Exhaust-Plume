"""Compare opposing and following air with and without a transverse wind.

Report only the forward portion against the air. A formal zero-impulse
distance exists only for a purely opposing stream.
Keep all missing pressure counts, all missing endpoints and all settings
without an interacting atmosphere visible in the comparison.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from math import isclose, isfinite, sqrt
import os
from pathlib import Path
from typing import Any

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume import counterflow as oppose
from exhaust_plume.models.plume.full_plume import _couple, coupled_decay_distance, oblique_decay_distance
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, ObliqueTurnCase, discharge
from exhaust_plume.products._visual_full import inventory_rows
from exhaust_plume.products.full_regions import sample_sr, sample_xyz
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import spatial_inventory, upwind_extents
from scripts import coverage_coflow as air, coverage_gas as gas, coverage_pairs as pairs, coverage_sections as sections
from scripts import pack_plume_overview as overview, validate_counterflow as evidence, validate_oblique_counterflow as photos
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

SPEEDS = (10., 25., 50., 100.)
TEMPLATE = Path(__file__).with_suffix('.html')
OUTPUT = COVERAGE/'counterflow.html'
CASES = COVERAGE/'counterflow_cases_v1.csv'
REGIONS = COVERAGE/'counterflow_regions_v1.csv'
TRANSFERS = COVERAGE/'counterflow_handoffs_v1.csv'
PRESSURE = COVERAGE/'counterflow_pressure_v1.csv'
INVENTORY = ('part', 'cell', 'at_least', 'below', 'start_m', *pairs.COLUMNS)
DETAILS = (*INVENTORY, 'upwind_edge_m')


def _launch(point):
  config = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True)
  if (config.wind_speed or canonical_digest(config) != point['input_digest_sha256']
      or not isinstance(config.profile, AlignedMixing) or config.profile.nodes != 128):
    raise ValueError('Counterflow requires the original 128-ring still-air control')
  ####
  core = air.launch(point)
  if (core.source != discharge(config) or core.route != point['route'] or core.stop != point['train_status']
      or len(core.cells) != (point['complete_cells'] or 0)):
    raise ValueError('The pressure treatment changed before adding counterflow')
  ####
  if core.route == 'train' and (len(core.grids) != 10 or any(g.stop != 'pressure-oscillation-decayed' for g in core.grids)):
    raise ValueError('Incomplete pressure evidence')
  ####
  return _couple(config, core)
####


def polygon_volumes(data):
  """Volumes between each pair of sampled rings in the 96-sided GLB.

  The wall diagonal changes at the two cut edges for mirror symmetry.
  The last term is the residual cubic contribution of those diagonals.
  For a straight axis this reduces to the polygonal frustum formula.
  Work in float64. The separate mesh audit reads actual float32 vertices.
  """
  n = 96
  t = data[:, 2]
  normals = np.column_stack((np.cos(t), np.sin(t)))
  dx = np.diff(data[:, :2], axis=0)
  a = np.einsum('ij,ij->i', normals[:-1], dx)[:, None]
  b = np.einsum('ij,ij->i', normals[1:], dx)[:, None]
  r, s = data[:-1, 3:], data[1:, 3:]
  diagonal = (2./n)*np.sin(np.diff(t))[:, None]*(s-r)
  return (n/6.*np.sin(2.*np.pi/n))*(a*r*r+b*s*s+r*s*(.5*(a+b)+diagonal))
####


# Leave room for conversion of individual vertices to float32 under the
# separate 0.5% check on the final GLB. Gas measurements always use the
# original flow, never these polygonal volumes.
VOLUME_LIMIT = .0045


def volume_errors(data, parts, caps):
  """Compare the preview against the gas volume of every disjoint region."""
  chords = polygon_volumes(data)
  volumes = np.sum(chords, axis=0)
  slots = {**{ratio: i for i, ratio in enumerate(pairs.LEVELS)}, 0.: 5}
  first = 0
  for p in parts:
    kind = p['part']
    if kind == 'band':
      index = slots[p['at_least']]
      value = volumes[index] if index == 1 else volumes[index]-volumes[index-1]
    elif kind == 'core':
      value = volumes[0]
    elif kind == 'layer':
      value = volumes[-1]-volumes[0]
    elif kind in ('cell', 'remainder'):
      end = caps[p['cell']-1] if kind == 'cell' else len(data)-1
      value = np.sum(chords[first:end, 0])
      first = end
    elif kind == 'retained':
      value = volumes[-1]
    elif kind == 'minimum':
      value = volumes[slots[p['at_least']]]
    else:
      raise ValueError('Unrecognized gas region')
    ####
    yield p, abs(float(value)/p['volume_m3']-1.)
  ####
####


def sample_volumes(flow, cuts, parts):
  """A small rim error can hide a large error in a thin shell near the cut."""
  arc = flow.sections.arc_m
  keep: set[int] = set()
  if isinstance(flow.case, ObliqueTurnCase):
    keep.add(int(np.argmax(flow.sections.center_m[:, 0])))
  ####
  for count in (24, 96, 384, len(arc), 0):
    view = sections.sample_sections(flow, cuts, strict_rims=True, retain=keep)
    encoded, _, traces, _ = view
    caps = [edge[2] for edge, _ in traces]
    errors = volume_errors(sections.decode_sections(encoded), parts, caps)
    refine = [p for p, error in errors if not error <= VOLUME_LIMIT]
    if not refine:
      return view
    ####
    if not count:
      break
    ####
    for p in refine:
      first = max(0, int(np.searchsorted(arc, p['start_m']))-1)
      last = min(len(arc)-1, int(np.searchsorted(arc, p['end_m']))+1)
      keep.update(np.linspace(first, last, min(last-first+1, count), dtype=int).tolist())
    ####
  ####
  raise ValueError('Insufficient preview volume accuracy for '+flow.case.case_id)
####


def _sample(flow, *, complete=False) -> dict[str, Any]:
  s = flow.sections
  for k in (0, len(s.arc_m)//2, len(s.arc_m)-1):
    point = sample_sr(flow, float(s.arc_m[k]), 0.)
    if (point is None or point != sample_xyz(flow, *s.center_m[k])
        or sample_sr(flow, float(s.arc_m[k]), 1.000001*float(s.radius_m[k])) is not None):
      raise ValueError('Ambiguous forward section at '+flow.case.case_id)
    ####
  ####
  checks = audit_gas(flow)
  error = max(value for key, value in checks.items() if key != 'occupied_states')
  cuts = concentration_regions(flow)
  inv = spatial_inventory(flow, cuts, include_gas=True)
  record = dict(case_id=flow.case.case_id, source_digest_sha256=canonical_digest(flow.case),
                route=flow.core.route, stop=flow.stop, inventory=inv.regions)
  parts = [_round({key: row[key] for key in INVENTORY}) for row in inventory_rows(record)]
  geometry, bounds, traces, worst = sample_volumes(flow, cuts, parts)
  through = [True, *(bool(c.radius_m[-1] > 0.) for c in cuts)]
  cycles = gas._cycles(flow, traces)
  rows = [a['values'] for a in cycles]
  if (len(rows) != flow.completed_cells or (flow.end_m is not None) != complete or error > 1.e-7
      or set(pairs.LEVEL_KEYS)-set(bounds) or parts[0]['part'] != 'retained'):
    raise ValueError('Incomplete forward inventory')
  ####
  projection = _round(upwind_extents(flow, cuts)) if flow.case.wind_mps[0] < 0. else None
  caps = [[a['outline'][2], r['peak_departure'], r['weak_count'], r['preview_rim_error_over_width']]
          for a, r in zip(cycles, rows, strict=True)]
  return dict(parts=parts, through=through, sections=geometry, bounds=bounds, caps=caps, cycles=rows, projection=projection,
              states=checks['occupied_states'], error=max(1.e-11, error), preview=max(1.e-7, worst))
####


def add_upwind(item, metrics):
  """Keep the displacement of the last disk separate from the largest projection of any gas."""
  row = item['case']
  if metrics is None:
    if row['opposing_mps']:
      raise ValueError('Missing upwind dimensions')
    ####
    edges = {}
  else:
    if not row['opposing_mps']:
      raise ValueError('No opposing stream for these dimensions')
    ####
    row.update(upwind_center_m=metrics['upwind_center_m'], upwind_center_at_arc_m=metrics['upwind_center_at_arc_m'],
               upwind_center_at_cut=metrics['upwind_center_at_cut'], upwind_total_edge_m=metrics['upwind_edge_m'])
    edges = {m['mass_fraction']: m['upwind_edge_m'] for m in metrics['upwind_contours']}
  ####
  for p in item['parts']:
    p['upwind_edge_m'] = (row.get('upwind_total_edge_m') if p['part'] == 'retained'
                          else edges.get(p['at_least']) if p['part'] == 'minimum' else None)
  ####
  return item
####


def _base(key, point, speed):
  return dict(setting=key, parent_case_id=point['case_id'], parent_sha256=point['input_digest_sha256'],
              opposing_mps=speed, nozzle=point['nozzle'], area_ratio=point['area_ratio'], lip_angle_deg=point['lip_angle_deg'],
              exit_diameter_m=point['exit_diameter_m'], ambient_Pa=point['ambient_Pa'], ambient_K=point['ambient_K'],
              pressure=point['route'], source_cells=point['complete_cells'], final_length_m=None,
              return_flow_resolved=False, production_claim_allowed=False)
####

def _trials(case, grids, *, section_limit=None):
  """Use each pressure trial's own discharge. Suppress endpoints beyond the cut."""
  rows = []
  opposing = isinstance(case, oppose.CounterflowCase)
  for g in grids:
    if g.stop != 'pressure-oscillation-decayed' or not g.reference_decay_m:
      raise ValueError('Incomplete pressure trial on a retained train')
    ####
    if opposing:
      end = oppose.counterflow_decay_distance(case, g.rings, g.reference_decay_m)
      if section_limit is not None and end is not None and end > section_limit*(1.+1.e-9):
        end = None
      ####
    elif isinstance(case, ObliqueTurnCase):
      end = oblique_decay_distance(case, g.rings, g.reference_decay_m)
    else:
      end = coupled_decay_distance(case, g.rings, g.reference_decay_m)
    ####
    rows.append(_round(dict(rings=g.rings, step_divisor=g.step_divisor, budget_multiplier=g.budget_multiplier,
                            reference_cells=g.cells, reference_decay_m=g.reference_decay_m, axial_decay_m=end,
                            beyond_forward_limit=end is None, minimum_axial_mach=g.minimum_axial_mach)))
  ####
  return rows
####


def _conditions(still, velocity, across=None):
  if velocity < 0.:
    cross = across.crosswind_speed if across else 0.
    return oppose.CounterflowCase.from_still(still, -velocity, crosswind_mps=(cross, 0.))
  ####
  parent = across if across is not None else still
  return parent.with_conditions(coflow_mps=velocity) if velocity else parent
####



def _field(base, point, flow, speed, balance=None):
  source, case, fields = flow.core.source, flow.case, flow.sections
  data = _sample(flow, complete=balance is None)
  retained = float(fields.arc_m[-1])
  last = sample_sr(flow, retained, 0.)
  assert last
  worst = max((r[k] for r in data['cycles'] for k in gas.BALANCES), default=None)
  whole = data['parts'][0]
  scale = point['scale_height_m']
  local = max(whole['maximum_diameter_m'], whole['end_m'])
  source_count = point['complete_cells']
  sound = sqrt(case.ambient_gas.gamma*case.ambient_temperature_K*case.ambient_gas.specific_gas_constant_JpkgK)
  cut = next(r for r in data['parts'] if r['part'] == 'minimum' and r['at_least'] == .1)
  if ((flow.completed_cells != source_count and flow.shock_end_m is not None)
      or (worst is not None and worst > 1.e-7)):
    raise ValueError('Inconsistent pressure transfer at '+case.case_id)
  ####
  if balance is not None:
    b = float(fields.entrained_kgps[-1])/source.mass_flow_kgps
    if (retained > balance.forward_limit_m*(1.+1.e-9)
        or (not case.crosswind_speed and (not isclose(balance.distance_m(b), retained, rel_tol=1.e-8)
                                         or balance.forward_limit_m >= balance.zero_impulse_m))):
      raise ValueError('Inconsistent counterflow limit at '+case.case_id)
    ####
    mean = (source.impulse_mps-b*speed)/(1.+b)
  else:
    if flow.stop != 'mixed-to-thresholds' or flow.completed_cells != len(flow.core.cells):
      raise ValueError('Incomplete following field at '+case.case_id)
    ####
    mean = float(fields.layer_velocity_mps[-1]*fields.tangent[-1, 0])
    base.update(final_length_m=flow.end_m, return_flow_resolved=None)
  ####
  row = dict(base, status=flow.stop, case_id=case.case_id, input_sha256=canonical_digest(case),
             impulse_mps=source.impulse_mps, wind_mach=case.wind_speed/sound, speed_ratio=source.impulse_mps/speed if speed else None,
             forward_limit_m=balance.forward_limit_m if balance else None, zero_impulse_m=balance.zero_impulse_m if balance else None,
             twice_wind_limit_m=(balance.distance_m((source.impulse_mps-2.*speed)/(3.*speed))
                                 if balance and not case.crosswind_speed and source.impulse_mps > 2.*speed else None),
             retained_m=retained, maximum_diameter_m=whole['maximum_diameter_m'],
             retained_cells=flow.completed_cells if source_count is not None else None, shock_end_m=flow.shock_end_m,
             last_imported_kgps=float(fields.entrained_kgps[-1]), last_mean_mps=mean,
             last_axis_fraction=last.exhaust_mass_fraction, last_axis_axial_mps=float(last.streamwise_velocity_mps*fields.tangent[-1, 0]),
             ten_end_m=cut['end_m'], ten_width_m=cut['maximum_diameter_m'], ten_open=data['through'][2],
             stations=len(fields.arc_m), occupied_states=data['states'],
             mass_error_bound=max(1.e-11, flow.audit.mass), exhaust_error_bound=max(1.e-11, flow.audit.exhaust),
             energy_error_bound=max(1.e-11, flow.audit.energy), momentum_error_bound=max(1.e-11, flow.audit.momentum),
             handoff_error_bound=worst, gas_error_bound=data['error'], preview_error_over_width=data['preview'],
             overexpanded=source.mach > 1. and source.pressure_Pa < case.ambient_pressure_Pa*(1.-1.e-9),
             cold=whole['min_temperature_K'] < 100., scale_caution=bool(scale and local > .1*float(scale)))
  if flow.core.route == 'train':
    limit = retained if flow.stop == 'counterflow-section-limit' else None
    data['trials'] = _trials(case, flow.core.grids, section_limit=limit)
  ####
  projection = data.pop('projection')
  return add_upwind(dict(data, case=_round(row)), projection)
####


AXIAL = (0., *SPEEDS, *(-v for v in SPEEDS))


def _one(key, point, still, axial, across=None):
  base = _base(key, point, max(0., -axial))
  if still is None:
    status = 'vacuum' if not point['ambient_Pa'] else 'expansion-only'
    return dict(case=dict(base, status=status))
  ####
  speed = abs(axial)
  if speed >= still.core.source.impulse_mps:
    return dict(case=dict(base, status='no-forward-range' if axial < 0 else 'outside-coflow-range'))
  ####
  if axial < 0.:
    cross = across.crosswind_speed if across else 0.
    result = oppose.with_counterflow(still, speed, crosswind_mps=(cross, 0.))
    return _field(base, point, result.flow, speed, result.balance)
  ####
  config = _conditions(still.case, axial, across)
  if discharge(config) != still.core.source:
    raise ValueError('Different discharge during following transport')
  ####
  return _field(base, point, _couple(config, still.core) if speed or across is not None else still, speed)
####


def transverse(controls):
  if not controls:
    return None
  ####
  cfg = FullPlumeCase.model_validate_json(json.dumps(controls[1]['input']), strict=True)
  if cfg.wind_mps != (0., air.FOLLOWING, 0.) or canonical_digest(cfg) != controls[1]['input_digest_sha256']:
    raise ValueError('Invalid transverse control at '+cfg.case_id)
  ####
  return cfg
####


def evaluate(group, velocities=AXIAL, *, crossed=False):
  key, controls, free = group
  original = controls[0] if controls else free
  still = _launch(original) if controls else None
  other = transverse(controls) if crossed else None
  return [_one(key, original, still, v, other) for v in velocities]
####


DIRECTIONS = tuple((cross, axial) for cross in (0., air.FOLLOWING) for axial in AXIAL)


def _both(group):
  key, controls, free = group
  point = controls[0] if controls else free
  source = _launch(point) if controls else None
  other = transverse(controls)
  return [_one(key, point, source, v, other if cross else None) for cross, v in DIRECTIONS]
####


def _validate(config, point, item, axial, across=None):
  row = item['case']
  speed = abs(axial)
  if (row['parent_sha256'] != point['input_digest_sha256'] or row['pressure'] != point['route']
      or row['source_cells'] != point['complete_cells'] or row['opposing_mps'] != max(0., -axial)
      or row['production_claim_allowed'] is not False):
    raise ValueError('Axial flow changed the source or pressure decision')
  ####
  if config is None:
    if (row['status'] != ('vacuum' if not point['ambient_Pa'] else 'expansion-only')
        or 'parts' in item or row['final_length_m'] is not None):
      raise ValueError('Wind coupled to an open expansion')
    ####
    return
  ####
  if speed >= discharge(config).impulse_mps:
    if row['status'] != ('no-forward-range' if axial < 0. else 'outside-coflow-range') or 'parts' in item:
      raise ValueError('Exhaust cannot supply the requested axial speed')
    ####
    return
  ####
  expected = _conditions(config, axial, across)
  if row['input_sha256'] != canonical_digest(expected) or row['case_id'] != expected.case_id:
    raise ValueError('Changed axial velocity or discharge')
  ####
  if axial < 0.:
    if (row['final_length_m'] is not None or row['return_flow_resolved'] is not False
        or not row['status'].startswith('counterflow-') or row['retained_m'] > row['forward_limit_m']
        or (across is None and (row['zero_impulse_m'] is None or row['forward_limit_m'] >= row['zero_impulse_m']))
        or (across is not None and row['zero_impulse_m'] is not None)
        or row['last_mean_mps'] < speed*(1.-1.e-7)):
      raise ValueError('Unjustified counterflow endpoint')
    ####
  elif (row['final_length_m'] != row['retained_m'] or row['status'] != 'mixed-to-thresholds'
        or row['zero_impulse_m'] is not None or row['forward_limit_m'] is not None):
    raise ValueError('Following field lost its mixing endpoint')
  ####
  errors = [row[k] for k in gas.BALANCES]+[row['gas_error_bound']]
  if (any(not 0. <= v <= 1.e-7 for v in errors) or not 0. <= row['preview_error_over_width'] <= sections.TOLERANCE
      or row['stations'] < 2 or row['occupied_states'] <= 0):
    raise ValueError('Missing a section, conservation check or measured geometry')
  ####
  _check_pressure(row, item['cycles'], item['parts'])
  _check_regions(row, item, crossed=across is not None)
####


def _check_pressure(row, faces, parts):
  cells = [a for a in parts if a['part'] == 'cell']
  count, end = row['retained_cells'], row['shock_end_m']
  if (row['pressure'] == 'bulk') != (count is None):
    raise ValueError('Unsupported count for the pressure adjustment')
  ####
  if not row['source_cells']:
    if count != row['source_cells'] or faces or cells or end != (0. if count == 0 else None):
      raise ValueError('A pressure control acquired a train')
    ####
    return
  ####
  if count != len(cells) or count != len(faces) or count > row['source_cells']:
    raise ValueError('Incomplete pressure transfer ledger')
  ####
  station, x = 0, 0.
  for i, (face, cell) in enumerate(zip(faces, cells, strict=True), 1):
    if (face['cell'] != i or cell['cell'] != i or face['start_m'] != x or cell['start_m'] != x
        or face['inlet_station'] != station or face['outlet_station'] <= station or face['end_m'] != cell['end_m']
        or face['end_m'] <= x or max(face[name] for name in gas.BALANCES) > 1.e-7):
      raise ValueError('Open handoff between pressure cells')
    ####
    x, station = face['end_m'], face['outlet_station']
  ####
  if count == row['source_cells']:
    persistence = row.get('persistence_cells', 2)
    if (end != x or end > row['retained_m']
        or [f['weak_count'] for f in faces[-persistence:]] != list(range(1, persistence+1))):
      raise ValueError('Missing the confirming weak pressure cycles')
    ####
  elif end is not None or row['opposing_mps'] == 0. or x > row['retained_m']:
    raise ValueError('Counterflow cut incorrectly recorded as decay')
  ####
####


def _check_regions(row, item, *, crossed=False):
  segments = [s for s in item['parts'] if s['part'] in ('retained', 'minimum')]
  levels = [s['at_least'] or 0. for s in segments]
  data = sections.decode_sections(item['sections'])
  if (levels != list(pairs.LEVELS) or len(item['through']) != len(levels)
      or (not crossed and not np.all(data[:, 1:3] == 0.))
      or (not row.get('oblique_turn') and np.any(np.diff(data[:, 0]) <= 0.))
      or (crossed and (np.any(np.diff(data[:, 1]) < 0.) or np.any(np.diff(data[:, 2]) < 0.)
                       or data[-1, 1] <= 0. or data[-1, 2] <= 0.))):
    raise ValueError('Incorrect axial section order')
  ####
  edges = [r['upwind_edge_m'] for r in segments]
  if row['opposing_mps']:
    center, edge = row['upwind_center_m'], row['upwind_total_edge_m']
    if (not 0. < center <= edge or not 0. <= row['upwind_center_at_arc_m'] <= row['retained_m']
        or edges[0] != edge or any(z is None or not 0. < z <= edge*(1.+1.e-7) for z in edges)
        or any(x > y*(1.+1.e-7) for x, y in zip(edges[1:-1], edges[2:], strict=True))
        or (not crossed and (edges != [p['end_m'] for p in segments] or center != edge or not row['upwind_center_at_cut']))):
      raise ValueError('Inconsistent upwind reach')
    ####
  elif any(x is not None for x in edges):
    raise ValueError('Upstream reach without an opposing wind')
  ####
  for k, (part, key) in enumerate(zip(segments, pairs.LEVEL_KEYS, strict=True)):
    if not all(isfinite(part[f]) for f in pairs.COLUMNS):
      raise ValueError('Nonfinite region property')
    ####
    slot, start, end = item['bounds'][key]
    if (slot != (k if k else 5) or start or not 0 < end < len(data)
        or bool(data[-1, 3+slot] > 0.) != item['through'][k]
        or not isclose(data[end, 0], part['end_x_m'], rel_tol=2.e-7)
        or not isclose(data[end, 1], part['end_drift_m'], rel_tol=2.e-7, abs_tol=1.e-12)
        or (not crossed and part['end_x_m'] != part['end_m'])
        or not isclose(2.*max(data[:, 3+slot]), part['maximum_diameter_m'], rel_tol=2.e-7)):
      raise ValueError('Wrong limit or width of an axial section')
    ####
  ####
  if (segments[0]['end_m'] != row['retained_m'] or segments[2]['end_m'] != row['ten_end_m']
      or segments[2]['maximum_diameter_m'] != row['ten_width_m'] or item['through'][2] != row['ten_open']):
    raise ValueError('Inconsistent retained contour')
  ####
  for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J'):
    for kinds in (('band',), ('core', 'layer')):
      total = sum(p[key] for p in item['parts'] if p['part'] in kinds)
      if not isclose(total, segments[0][key], rel_tol=2.e-6):
        raise ValueError('Adjacent gas regions do not sum to the retained field')
      ####
    ####
  ####
  check_caps(row, item, data)
  volumes = volume_errors(data, item['parts'], [face[0] for face in item['caps']])
  if not all(error <= VOLUME_LIMIT for _, error in volumes):
    raise ValueError('Simplified geometry changes the gas volume')
  ####
####


def check_caps(row, item, data):
  """Preserve each handoff in the simplified geometry, including the last partial cell."""
  caps, pieces = item['caps'], item['parts']
  cells = [p for p in pieces if p['part'] == 'cell']
  tail = [p for p in pieces if p['part'] == 'remainder']
  if len(caps) != (row['retained_cells'] or 0) or len(cells) != len(caps):
    raise ValueError('Incorrect number of pressure faces')
  ####
  if row['pressure'] != 'train':
    if tail or caps:
      raise ValueError('Unexpected pressure regions in a control')
    ####
    return
  ####
  core = next(p for p in pieces if p['part'] == 'core')
  end = item['bounds']['core'][2]
  previous, arc = 0, 0.
  for number, ((i, peak, weak, error), cell) in enumerate(zip(caps, cells, strict=True), 1):
    if (cell['cell'] != number or cell['start_m'] != arc or not previous < i <= end
        or not isclose(data[i, 0], cell['end_x_m'], rel_tol=2.e-7)
        or not isclose(data[i, 1], cell['end_drift_m'], rel_tol=2.e-7, abs_tol=1.e-12)
        or not 0. <= error <= sections.TOLERANCE or not 0. <= peak < float('inf') or weak not in range(row.get('persistence_cells', 2)+1)):
      raise ValueError('Shifted or invalid shared pressure face')
    ####
    previous, arc = i, cell['end_m']
  ####
  if (len(tail) != int(previous < end) or not (0 < end < len(data))
      or (tail and (tail[0]['start_m'] != arc or tail[0]['end_m'] != core['end_m'] or row['shock_end_m'] is not None))
      or (not tail and core['end_m'] != arc)):
    raise ValueError('Incomplete accounting at the core cut')
  ####
  for key in ('volume_m3', 'gas_mass_kg', 'total_enthalpy_J', 'internal_plus_kinetic_energy_J'):
    if not isclose(sum(p[key] for p in cells+tail), core[key], rel_tol=2.e-6):
      raise ValueError('Pressure regions fail to recover the core inventory')
    ####
  ####
####

def _check_trials(row, trials, shared, primary, *, check_distances=True, expected=10):
  """Record a range only when all required endpoints are inside their own forward interval."""
  speed = row['axial_mps']
  if len(trials) != expected or len(shared) != expected:
    raise ValueError('Missing a supported pressure check at '+row['setting'])
  ####
  endpoints, counts = [], []
  found = False
  for trial, other in zip(trials, shared, strict=True):
    n, step, budget, _, cells, still, across, minimum, along, diagonal = other
    if row['crosswind_mps']:
      still, along = across, diagonal
    ####
    if [trial[k] for k in ('rings', 'step_divisor', 'budget_multiplier',
                           'reference_cells', 'minimum_axial_mach')] != [n, step, budget, cells, minimum]:
      raise ValueError('Different reference trial at '+row['setting'])
    ####
    end = trial['axial_decay_m']
    if (trial['beyond_forward_limit'] != (end is None) or (end is None and speed >= 0.)
        or (end is not None and not 0. < end < float('inf'))
        or (check_distances and ((speed == 0. and end != still) or (speed == air.FOLLOWING and end != along)))):
      raise ValueError('Invalid coupled pressure evidence at '+row['setting'])
    ####
    if n == primary and step == 1 and budget == 1:
      reference = row['shock_end_m']
      if (found or row['source_cells'] != cells or (end is None) != (reference is None)
          or (end is not None and not isclose(end, reference, rel_tol=2.e-7))):
        raise ValueError('Primary pressure trial differs from the section field')
      ####
      found = True
    ####
    if end is not None:
      endpoints.append(end)
      counts.append(cells)
    ####
  ####
  if not found:
    raise ValueError('Missing primary pressure trial')
  ####
  complete = len(endpoints) == len(trials)
  row.update(pressure_trials=len(trials), censored_pressure_trials=len(trials)-len(endpoints),
             decay_earliest_m=min(endpoints) if complete else None, decay_latest_m=max(endpoints) if complete else None,
             decay_fewest_cells=min(counts) if complete else None, decay_most_cells=max(counts) if complete else None)
####



def _source_match(control, result):
  """The independent four-wind study supplies the same still and +50 m/s fields."""
  row = result['case']
  if (row['input_sha256'] != control['input_digest_sha256'] or row['pressure'] != control['route']
      or row['retained_cells'] != control['complete_cells'] or row['shock_end_m'] != control['shock_end_m']):
    raise ValueError('Axial comparison diverges from the common wind control at '+row['setting'])
  ####
  parts = [p for p in result['parts'] if p['part'] in ('retained', 'minimum')]
  for p, values in zip(parts, control['fields'], strict=True):
    if any(not isclose(p[k], x, rel_tol=1.e-7, abs_tol=1.e-12) for k, x in zip(pairs.COLUMNS, values, strict=True)):
      raise ValueError('Different gas or geometry for '+row['setting'])
    ####
  ####
####


def assemble(jobs, results, *, reference=None):
  """Cross-check complete temperatures, gas inventories, stops and all four shared wind fields."""
  if reference is None:
    reference = air.read_study()
  ####
  series, cases, parts, faces, trials = {}, [], [], [], []
  for (key, base, free), items in zip(jobs, results, strict=True):
    if key in series or key not in reference:
      raise ValueError('Missing or repeated axial control')
    ####
    point = base[0] if base else free
    source = {k: point[k] for k in overview.LAUNCH}
    config = FullPlumeCase.model_validate_json(json.dumps(point['input']), strict=True) if base else None
    if bool(base) != ('fields' in reference[key]):
      raise ValueError('Wind interaction changed at '+key)
    ####
    across = transverse(base)
    group: dict[str, Any] = dict(source=source, input=point['input'] if base else None, fields=[], crossed=[])
    for (cross, axial), item in zip(DIRECTIONS, items, strict=True):
      _validate(config, point, item, axial, across if cross else None)
      if base and axial in (0., air.FOLLOWING):
        _source_match(reference[key]['fields'][(2 if axial else 0)+int(bool(cross))], item)
      ####
      row = dict(axial_mps=axial, crosswind_mps=cross, **item['case'])
      if row['setting'] != key or row['parent_case_id'] != point['case_id']:
        raise ValueError('Detached axial wind case')
      ####
      cases.append(row)
      view: dict[str, Any] = dict(case=row)
      if 'parts' in item:
        tag = dict(setting=key, axial_mps=axial, crosswind_mps=cross, case_id=row['case_id'], input_sha256=row['input_sha256'], stop=row['status'])
        for p in item['parts']:
          touch = item['through'][pairs.LEVELS.index(p['at_least'])] if p['part'] == 'minimum' else None
          parts.append(dict(tag, touches_last_section=touch, **p))
        ####
        if row['pressure'] == 'train':
          _check_trials(row, item['trials'], reference[key]['trials'], point['input']['march']['rings'])
          trials.extend(dict(tag, **g) for g in item['trials'])
          view['trials'] = item['trials']
        elif item.get('trials'):
          raise ValueError('Pressure checks applied to a field without a supported train')
        ####
        faces.extend(dict(tag, **f) for f in item['cycles'])
        view.update(sections=sections.compact_sections(item['sections']), bounds=item['bounds'], through=item['through'],
                    parts=[[p[k] for k in DETAILS] for p in item['parts']],
                    caps=item['caps'], ends=[f['end_m'] for f in item['cycles']])
      ####
      group['crossed' if cross else 'fields'].append(view)
    ####
    series[key] = group
  ####
  if len(cases) != len(series)*len(DIRECTIONS):
    raise ValueError('Missing axial outputs')
  ####
  return series, cases, parts, faces, trials
####


def _columns(rows):
  # Expansion windows have no field. Give them explicit empty cells
  # independent of the order in which operating conditions were solved.
  keys = dict.fromkeys(k for r in rows for k in r)
  return [dict(keys, **row) for row in rows]
####


def geometry_page(template):
  """Bind the same 3D inspection and mesh downloads in both pressure studies."""
  page = sections.with_section_geometry(template.read_text(encoding='utf-8'))
  marker = '/* WIND_VIEW */'
  if page.count(marker) != 1:
    raise ValueError('Expected one wind viewer')
  ####
  return page.replace(marker, template.with_name('coverage_wind_view.js').read_text(encoding='utf-8').rstrip())
####


def render(series):
  from scripts import validate_counterflow_profiles as profiles

  payload = dict(speeds=SPEEDS, axial=AXIAL, cross=air.FOLLOWING, levels=pairs.LEVELS, keys=pairs.LEVEL_KEYS, names=DETAILS,
                 cases=series, comparison=evidence.compare(), wake=evidence.wake(), spray=photos.published())
  inspector = TEMPLATE.resolve().parents[1]/'src/exhaust_plume/products/plume_parts.html'
  page = geometry_page(TEMPLATE)
  for marker, replacement in (
      ('/* AXIAL_DATA */', pairs._payload(payload)),
      ('<!-- CENTERLINE -->', profiles.fragment(profiles.compare())),
      ('/* WIND_PARTS */', TEMPLATE.with_name('coverage_counterflow_parts.js').read_text(encoding='utf-8').rstrip()),
      ('/* REGION_VIEWER */', pairs._payload(inspector.read_text(encoding='utf-8'))),
  ):
    if page.count(marker) != 1:
      raise ValueError('Missing counterflow template slot '+marker)
    ####
    page = page.replace(marker, replacement)
  ####
  return page
####


def products(data):
  series, cases, parts, faces, trials = data
  if len(series) != 441 or not faces or not parts or not trials:
    raise ValueError('Incomplete reference grid for the axial comparison')
  ####
  return {OUTPUT: render(series), CASES: csv_text(_columns(cases)), REGIONS: csv_text(parts),
          TRANSFERS: csv_text(faces), PRESSURE: csv_text(trials)}
####


def publish(data, check):
  files = products(data)
  for path, text in files.items():
    if check:
      if not path.is_file() or path.read_text(encoding='utf-8') != text:
        raise ValueError('Missing or stale '+path.name)
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
####


def build():
  jobs = list(air.groups())
  workers = int(os.environ.get('PLUME_STUDY_WORKERS', '1'))
  if workers <= 1:
    return assemble(jobs, map(_both, jobs))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(jobs, pool.map(_both, jobs))
  ####
####

def roadmap(groups, following, *, path=CASES):
  """Count forward fields without overwriting any endpoint or pressure decision."""
  by_source = {(c['source'], air.FOLLOWING if c['shape'] == 'curved' else 0.): c for c in following}
  by_group = {r['id']: r for r in groups}
  for g in groups:
    g.update(opposed_attempts=0, opposed_outputs=0, opposed_trains=0, opposed_cells=0, opposed_bulk=0,
             opposed_open=0, opposed_interrupted=0, opposed_primary=0, opposed_censored=0, opposed_geometry=0)
  ####
  with path.open(encoding='utf-8', newline='') as stream:
    records = list(csv.DictReader(stream))
  ####
  keys = {(r['setting'], float(r['crosswind_mps']), float(r['axial_mps'])): r for r in records}
  sources = {(s, u) for s, u, _ in keys}
  if (len(keys) != len(records) or len(keys) != len({s for s, _ in sources})*len(DIRECTIONS)
      or not sources.issuperset(by_source) or {(u, v) for _, u, v in keys} != set(DIRECTIONS)):
    raise ValueError('Incomplete or repeated axial settings')
  ####
  cases = []
  for source, cross in sorted(sources):
    if (source, cross) not in by_source:
      if any(keys[source, cross, v]['status'] not in ('vacuum', 'expansion-only') for v in AXIAL):
        raise ValueError('Missing axial control for '+source)
      ####
      continue
    ####
    field = by_source[source, cross]
    g = by_group[field['group']]
    parent, control, common = keys[source, 0., 0.], keys[source, cross, 0.], keys[source, cross, air.FOLLOWING]
    if (parent['case_id'] != control['parent_case_id'] or common['case_id'] != field['case_id']
        or not isclose(float(control['ten_end_m']), field['reference_path_m'], rel_tol=1.e-7)
        or not isclose(float(common['ten_end_m']), field['end_m'], rel_tol=1.e-7)):
      raise ValueError('Changed reference fields at '+source)
    ####
    for speed in SPEEDS:
      row = keys[source, cross, -speed]
      count = int(row['retained_cells']) if row['retained_cells'] else None
      end = float(row['shock_end_m']) if row['shock_end_m'] else None
      train, bulk = field['route'] == 'train', field['route'] == 'bulk'
      complete = train and end is not None
      censored = int(row['censored_pressure_trials']) if train else 0
      if (row['parent_case_id'] != parent['case_id'] or row['parent_sha256'] != parent['input_sha256']
          or row['pressure'] != field['route'] or row['final_length_m'] or row['return_flow_resolved'] != 'False'
          or row['production_claim_allowed'] != 'False' or float(row['opposing_mps']) != speed
          or not row['status'].startswith('counterflow-') or row['ten_open'] not in ('True', 'False')
          or float(row['retained_m']) > float(row['forward_limit_m'])
          or (not cross and float(row['retained_m']) >= float(row['zero_impulse_m']))
          or (cross and row['zero_impulse_m'])
          or not 0. < float(row['upwind_center_m']) <= float(row['upwind_total_edge_m'])
          or bulk != (count is None) or (bulk and end is not None)
          or (not bulk and not train and (count != 0 or end != 0.))
          or (train and (int(row['source_cells']) != field['complete_cells'] or int(row['pressure_trials']) != 10
                         or not 0 <= censored <= 10 or (not censored and not complete)
                         or (complete and censored == 10) or bool(row['decay_earliest_m']) != (censored == 0)
                         or bool(row['decay_latest_m']) != (censored == 0)))
          or (train and ((count == field['complete_cells']) != complete or count is None
                         or not 0 <= count <= field['complete_cells'] or (end is not None and (end <= 0. or end > float(row['retained_m'])))))):
        raise ValueError('Unverified opposing field for '+source)
      ####
      opened = row['ten_open'] == 'True'
      geometric = row['status'] == 'counterflow-section-limit'
      g['opposed_geometry'] += int(geometric)
      g['opposed_attempts'] += 1
      g['opposed_outputs'] += 1
      g['opposed_trains'] += int(complete and not censored)
      g['opposed_primary'] += int(complete)
      g['opposed_censored'] += censored
      g['opposed_interrupted'] += int(train and not complete)
      g['opposed_cells'] += count or 0
      g['opposed_bulk'] += int(bulk)
      g['opposed_open'] += int(opened)
      cases.append(dict(group=g['id'], source=source, route=field['route'], speed=speed, open=opened, cross=cross,
                        geometry_limit=geometric, zero_impulse_m=None if cross else float(row['zero_impulse_m']),
                        comparison=f'counterflow.html#{source}/{speed:g}/{pairs.LEVELS.index(.1)}/{cross:g}',
                        case_id=row['case_id'], cells=count, pressure_end_m=end, censored=censored, source_cells=field['complete_cells'],
                        reference_path_m=field['reference_path_m'], **{k: float(row[k]) for k in (
                          'retained_m', 'last_axis_fraction', 'ten_end_m', 'ten_width_m', 'upwind_center_m', 'upwind_total_edge_m')}))
    ####
  ####
  return cases
####


def summary(cases):
  rows = [
    '#### How far does exhaust travel against the air?',
    '',
    'For an aft-facing nozzle, a headwind on the vehicle travels **with** the exhaust. A relative wind from behind the',
    'vehicle travels **against** it. The [axial comparison](coverage/counterflow.html) includes both directions and',
    'zero axial wind at every reference setting, with and without 50 m/s of crosswind. Choose a source in',
    'the [opposing-air matrix](coverage/index.html#opposed) to compare size, gas properties and cycle boundaries.',
    '',
    '| Crosswind | Opposing speed | Early geometric cuts | Forward regions | 10% contour closed | 10% still open | Primary decay | All ten grids | Complete primary cycles | Bulk |',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
  ]
  for cross, speed in sorted({(r['cross'], r['speed']) for r in cases}):
    flows = [r for r in cases if r['speed'] == speed and r['cross'] == cross]
    early = sum(r['geometry_limit'] for r in flows)
    routes = Counter(r['route'] for r in flows)
    primary = sum(r['pressure_end_m'] is not None and r['route'] == 'train' for r in flows)
    agreed = sum(r['route'] == 'train' and not r['censored'] for r in flows)
    opened = sum(r['open'] for r in flows)
    cells = sum(r['cells'] or 0 for r in flows)
    rows.append(f"| {cross:g} m/s | {speed:g} m/s | {early:,} | {len(flows):,} | {len(flows)-opened:,} | {opened:,} | {primary:,} | "
                f"{agreed:,} | {cells:,} | {routes['bulk']:,} |")
  ####
  rows += [
    '',
    'The [forward portions](coverage/counterflow_cases_v1.csv) stop by the section where mean axial speed equals opposing',
    'speed. Open means the [10% region](coverage/counterflow_regions_v1.csv) still touches the last section. Even a',
    'closed contour describes the forward branch only. An [interrupted train](coverage/counterflow_handoffs_v1.csv)',
    'retains whole pressure cycles and has no reported shock endpoint. Bulk rows have no resolved cycle count.',
    'Matched and subsonic cases have no external train in this model. Open expansions and vacuum retain no wind coupling.',
    '',
    'The [combined wind](coverage/counterflow.html#round-9-0/under/50/2/50) can turn the jet too sharply to retain',
    'unique sections. In those cases the solver stops early and rechecks the remaining gas. The crosswind contributes',
    'lateral momentum. There is no zero of the vector impulse to report.',
    '',
    'Without crosswind, in the [pressure checks](coverage/counterflow_pressure_v1.csv) every one of the 49 trains reaches decay on all',
    'ten grids against 10, 25 and 50 m/s. Against 100 m/s, 29 trains have no grid that reaches decay before',
    'the cut, and 20 have between one and nine. The 13 primary endpoints in that row lack a complete numerical',
    'range. Any one of the ten trials that ends beyond the forward cut prevents reporting that range.',
    '',
    'For [four other jets](coverage/counter_profiles.html), the default model retains too much tracer on the axis.',
    'Of 138 concentration readings fully inside the comparison interval, 88 lie below the lowest value the model',
    'allows there. Changing how rapidly the jet takes in opposing water can move the cut but cannot reduce this',
    'minimum. The [check](validation/supplements/tsunoda_counterflow_v1/README.md) uses water in a channel.',
    'At four labelled [cross sections](coverage/counter_profiles.html#opposedWidths) in other water jets,',
    'calculated 20% dye widths average 61% low. The observed widths all exceed the maximum width the model permits before the cut.',
    '',
    'The formal zero of forward impulse lay farther downstream than the measured mean stagnation point at all 21',
    'comparable [cold-jet observations](validation/supplements/bernero_counterflow_v1/README.md). The median absolute',
    'difference was 22.1%. Even the earlier speed cut exceeded two measurements. In a',
    'separate [photographic study](validation/supplements/margason_counterflow_v1/README.md), the momentum distance',
    'was longer than four visible wakes and shorter than three. Keep the observations separate. Pressure feedback,',
    'recirculation and wake geometry remain open issues. The forward field has no final length in opposing air.',
    '',
    'Use **Inspect in 3D** for [colored wind regions](full_plumes.md#inspect-the-gas-in-three-dimensions). The files',
    'keep the 86 partial segments separate from the 14,377 complete cycles across all winds. The',
    '[binary mesh checks](coverage/counterflow_meshes_v1.json) compare both partitions with the solver volumes.',
    '',
    'With 50 m/s across the jet, the only primary train interrupted at −50 m/s is the',
    '[round 9∶1 at 20 km](coverage/counterflow.html#round-9-0/alt-20/50/2/50). At −100 m/s no trial reaches',
    'decay before its cut. The [eight angled jets](validation/supplements/margason_counterflow_v1/oblique_comparison.csv)',
    'show why the last center and the upstream edge are different measurements. In panel 15c the retained gas',
    'reaches 3.29 diameters upstream and the photographed water spray reaches about six.',
    '',
  ]
  return rows
####



def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  publish(build(), args.check)
####


if __name__ == '__main__':
  main()
####
