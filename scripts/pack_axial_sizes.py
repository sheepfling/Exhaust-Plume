"""Join the signed wind studies to their four shared controls in the size guide."""

from __future__ import annotations

import json
from math import expm1, isfinite, pi, sqrt
from typing import Any

from exhaust_plume.models.plume.full_core import _bulk
from exhaust_plume.models.plume.full_source import AlignedMixing, discharge
from scripts import coverage_counterflow as wind, coverage_opposing_limits as thresholds, coverage_turnback as turn

SIZES = ('status', 'input_sha256', 'pressure', 'retained_cells', 'shock_end_m', 'pressure_trials',
         'censored_pressure_trials', 'final_length_m', 'turn_m', 'cold', 'scale_caution', 'overexpanded')


def _field(view, setting, axial, cross, *, control=None, forward=None):
  """Separate the plotted forward path from a completed endpoint, even for identical gas cuts."""
  r = view['case']
  if (r['setting'] != setting or r['axial_mps'] != axial or r['crosswind_mps'] != cross
      or r['production_claim_allowed'] or bool(r.get('oblique_turn')) != (forward is not None)):
    raise ValueError('Detached signed wind or different operating point at '+setting)
  ####
  if forward is not None and (forward['case']['parent_sha256'] != r['parent_sha256']
                              or forward['case']['status'] != r['forward_status']
                              or forward['case'].get('retained_m') != r['forward_path_m']):
    raise ValueError('Turn lost its original forward comparison')
  ####
  if 'parts' not in view:
    if ((forward is None and r['status'] not in ('vacuum', 'expansion-only'))
        or (forward is not None and r['status'] not in ('section-overlap', 'turn-before-transfer', 'reverse-ring-risk'))
        or r.get('final_length_m') is not None or r.get('shock_end_m') is not None or control is not None):
      raise ValueError('Missing geometry in a coupled wind case')
    ####
    return dict(status=r['status'])
  ####
  items = [dict(zip(wind.DETAILS, v, strict=True)) for v in view['parts'] if v[0] in ('minimum', 'retained')]
  if control is not None:
    wind._source_match(control, dict(case=r, parts=items))
  ####
  complete = axial >= 0. or forward is not None
  if (r['status'] not in ('mixed-to-thresholds', 'counterflow-speed-limit', 'counterflow-section-limit')
      or complete != (r['status'] == 'mixed-to-thresholds') or complete != bool(r['final_length_m'])
      or r['retained_m'] != items[0]['end_m'] or (complete and r['retained_m'] != r['final_length_m'])
      or r['ten_end_m'] != items[2]['end_m'] or r['ten_open'] != view['through'][2]
      or (complete and r['ten_open']) or (r['pressure'] == 'bulk') != (r['retained_cells'] is None)
      or (r['pressure'] == 'train' and complete and not r['shock_end_m'])):
    raise ValueError('Incorrect forward cut, pressure train or mixing distance')
  ####
  values = []
  for level, field in zip(wind.pairs.LEVELS, items, strict=True):
    fields = [field[k] for k in wind.pairs.COLUMNS]
    if ((level or None) != field['at_least'] or not all(map(isfinite, fields))
        or field['min_x_m'] > field['max_x_m'] or not 0. < field['end_m'] <= r['retained_m']):
      raise ValueError('Invalid operating measures')
    ####
    values.append(fields)
  ####
  return dict({k: r[k] for k in SIZES if k in r}, fields=values, through=view['through'])
####


def _balance(case, primary):
  """Scales for arbitrary straight winds, limited to the aligned reference survey.

  Recover the uncontracted pressure coordinates from the still-air centers.
  Here the core contraction exponent is exactly one. After transfer the
  gas constants are identical, so the local excess temperature lies between
  f*(T_jet-Ta) and f*(T0-Ta) for all following speeds below j. The local
  speed excess is bounded by f*j. Both tests must be satisfied by the
  requested final concentration or this shortcut is inapplicable.
  """
  gas, mix, profile = case.gas, case.mixing, case.profile
  if (case.wind_speed or not isinstance(profile, AlignedMixing) or not profile.local_limits
      or gas != case.ambient_gas or mix.core_radius_exponent != 1. or not 0. < mix.initial_development <= 1.
      or case.extent.max_arc_length_m is not None or not 0. < profile.rim_fraction < 1.):
    raise ValueError('The axial calculation requires a shared gas, a developed inlet and aligned local limits')
  ####
  state = discharge(case)
  mass, j, cp = state.mass_flow_kgps, state.impulse_mps, gas.specific_heat_pressure_JpkgK
  r = gas.specific_gas_constant_JpkgK
  pa, ta = case.ambient_pressure_Pa, case.ambient_temperature_K
  t0, fraction = case.total_temperature_K, case.extent.exhaust_fraction
  tjet = t0-.5*j*j/cp
  if (tjet <= 0. or fraction > min(wind.pairs.LEVELS[1:])
      or fraction*j > case.extent.relative_speed_mps
      or fraction*max(abs(t0-ta), abs(tjet-ta)) > case.extent.temperature_difference_K):
    raise ValueError('Local concentration alone does not bound the end of this jet')
  ####
  radius = sqrt(mass*r*tjet/(pi*pa*j))
  length = 2.*mix.development_diameters*radius
  scale = sqrt(mass*r*ta/(pi*pa*j))/(2.*mix.shear_coefficient)
  if not 0. < length < float('inf') or not 0. < scale < float('inf'):
    raise ValueError('Indeterminate air entrainment scale')
  ####

  def coordinate(x):
    # At zero air velocity b(x) = G(x)/scale. Integrate 1+b from the exit.
    ramp = x+length*expm1(-x/length)
    return x+(.5*x*x-(1.-mix.initial_development)*length*ramp)/scale
  ####

  route = primary['route']
  ends = list(map(coordinate, primary['cycle_ends_m']))
  if ((route == 'train') != bool(ends) or route not in ('train', 'bulk', 'subsonic', 'matched')
      or len(ends) != (primary['complete_cells'] or 0)
      or any(not a < b < float('inf') for a, b in zip([0., *ends], ends, strict=False))):
    raise ValueError('Missing or inconsistent reference pressure stations')
  ####
  core = ends[-1] if ends else float(_bulk(case, state)[0].x_m[-1]) if route == 'bulk' else 0.
  return dict(impulse_mps=j, mass_flow_kgps=mass, cp_JkgK=cp, gas_constant_JkgK=r, scale_m=scale,
              development_m=length, transfer_m=core, cycle_ends_m=ends)
####


def _join(group, key, base, boundaries):
  if (boundaries['parent_sha256'] != base['fields'][0]['input_digest_sha256']
      or boundaries['pressure'] != base['fields'][0]['route']):
    raise ValueError('Different source in the direct speed comparison')
  ####
  source = wind.FullPlumeCase.model_validate_json(json.dumps(group['input']), strict=True)
  if source.wind_speed or wind.canonical_digest(source) != boundaries['parent_sha256']:
    raise ValueError('Incorrect still-air input for the signed comparison')
  ####
  still = base['fields'][0]
  balance = _balance(source, still)
  caps = group['fields'][0]['caps']
  if (len(caps) != len(still['cycle_ends_m'])
      or (caps and [c[2] for c in caps[-2:]] != [1, 2])
      or any(not 0. <= c[1] < float('inf') or c[2] not in (0, 1, 2) for c in caps)):
    raise ValueError('Missing or inconsistent pressure amplitudes')
  ####
  balance['peak_departures'] = [c[1] for c in caps]
  balance['weak_counts'] = [c[2] for c in caps]
  data: dict[str, Any] = dict(limits=boundaries, input=group['input'], balance=balance)
  for cross, name in ((0., 'fields'), (turn.OBLIQUE, 'crossed')):
    runs = []
    for u, view in zip(wind.AXIAL, group[name], strict=True):
      control = base['fields'][(2 if u else 0)+int(bool(cross))] if u in (0., wind.air.FOLLOWING) else None
      runs.append(_field(view, key, u, cross, control=control))
    ####
    data[name] = runs
  ####
  return data
####


def _inlet_limits(key, group):
  """Test every pressure trial against the same direct-wind cut as its mapped disks."""
  from scripts import coverage_signed_inlets as signed

  case = wind.FullPlumeCase.model_validate_json(json.dumps(group['input']), strict=True)
  digest = wind.canonical_digest(case)
  trials = group['trials']
  names = [r['trial'] for r in trials]
  if (len(names) != len(set(names)) or len(names) != (15 if group['model'] == 'extended' else 10)
      or signed.inlet.PRIMARY not in names or case.march.rings != 32):
    raise ValueError('Missing pressure trials at '+key)
  ####
  limits = []
  for r in trials:
    adjusted = case.model_copy(update={'march': case.march.model_copy(update={'rings': r['rings']}),
                                       'verification_rings': ()})
    limits.append(thresholds.forward_limits(adjusted, r['reference_decay_m']))
  ####
  index = names.index(signed.inlet.PRIMARY)
  primary = limits[index]
  if trials[index]['rings'] != case.march.rings or trials[index]['completed_cycles'] != len(group['fields'][0]['caps']):
    raise ValueError('Different primary train at '+key)
  ####
  tested = [item.transfer_mps for item in limits]
  cuts = {f'exhaust_{round(100*f)}_limit_mps': primary.concentration_mps(f) for f in thresholds.CUTS}
  for speed in wind.SPEEDS:
    view = group['fields'][wind.AXIAL.index(-speed)]
    row = view['case']
    if (row['parent_sha256'] != digest or (speed < primary.transfer_mps) != bool(row['shock_end_m'])
        or row['pressure_trials'] != len(tested) or row['censored_pressure_trials'] != sum(speed >= v for v in tested)
        or [v is None for v in view['trial_ends']] != [speed >= v for v in tested]
        or view['through'][1:] != [speed >= v for v in cuts.values()]):
      raise ValueError(f'Speed boundaries disagree with the signed inlet at {key} and {speed:g} m/s')
    ####
  ####
  return dict(pressure='train', parent_sha256=digest, transfer_limit_mps=primary.transfer_mps,
              all_grids_limit_mps=min(tested), last_grid_limit_mps=max(tested), **cuts)
####


def inlets(alternatives, study=None):
  """Join an optional pressure comparison only at its own qualified operating point."""
  from scripts import coverage_signed_inlets as signed

  table = {}
  for key, group in signed.read() if study is None else study:
    base = alternatives.get(key)
    if (not base or group['model'] != base['model'] or key in table or
        any(v['case']['inlet'] != group['model'] or v['case']['parent_sha256'] != base['fields'][0]['input_digest_sha256']
            for v in signed.views(group))):
      raise ValueError('Mismatched signed inlet at '+key)
    ####
    data = _join(group, key, base, _inlet_limits(key, group))
    data['turns'] = [_field(view, key, -u, turn.OBLIQUE, forward=group['crossed'][wind.AXIAL.index(-u)])
                     for u, view in zip(wind.SPEEDS, group['turns'], strict=True)]
    table[key] = data
  ####
  if table.keys() != alternatives.keys():
    raise ValueError('Incomplete signed inlet comparison')
  ####
  return table
####


def read(standard):
  cases = turn.reference()
  limits = thresholds.read_limits()
  if standard.keys() != cases.keys():
    raise ValueError('Different sets of nozzles or atmospheres in the signed comparison')
  ####
  table = {}
  for key, group in cases.items():
    base = standard[key]
    if (group['source'] != base['source'] or bool(group['input']) != ('fields' in base)):
      raise ValueError('Wrong source for axial comparison at '+key)
    ####
    if not group['input']:
      continue
    ####
    boundaries = limits.pop(key)
    data = _join(group, key, base, boundaries)
    table[key] = data
  ####
  del cases
  if limits:
    raise ValueError('Unpaired speed controls')
  ####
  source = turn.OUTPUT.read_text(encoding='utf-8')
  payload = json.loads(source.split('id="payload">', 1)[1].split('</script>', 1)[0])
  if (payload['names'] != list(wind.DETAILS) or payload['speeds'] != list(wind.SPEEDS)
      or payload['levels'] != list(wind.pairs.LEVELS) or payload['cases'].keys() != standard.keys()):
    raise ValueError('Different signed and turning cases')
  ####
  for key, entry in table.items():
    turns = []
    for speed, (prior, new) in zip(wind.SPEEDS, payload['cases'][key]['pairs'], strict=True):
      if _field(prior, key, -speed, turn.OBLIQUE) != entry['crossed'][wind.AXIAL.index(-speed)]:
        raise ValueError('Stale oblique cuts at '+key)
      ####
      turns.append(_field(new, key, -speed, turn.OBLIQUE, forward=prior))
    ####
    entry['turns'] = turns
  ####
  return dict(vectors=wind.AXIAL, speeds=wind.SPEEDS, transverse=turn.OBLIQUE, cases=table)
####
