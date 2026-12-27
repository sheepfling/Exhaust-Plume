"""Full plume dimensions for the pressure, nozzle, discharge and wind studies."""

from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
from textwrap import fill
from typing import Any

from exhaust_plume.models.nozzle.area_mach import calc_area_mach_ratio
from exhaust_plume.models.plume.full_plume import SweepOverlapError, with_crossflow
from exhaust_plume.models.plume.full_source import (
  PRESSURE_RINGS, ConvergentNozzle, FullPlumeCase, PlumeMixing, RadialMixing, design_exit, discharge,
)
from exhaust_plume.models.plume.full_source import study_nozzle as _contour
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.util.atmosphere.pdas_atmosphere_interpolator import calculateAtmosphereStateFromGeopotentialAltitude
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts.coverage_probes import study_cases

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/products/visual_full_v1.json'
FULL_GRIDS = PRESSURE_RINGS
CHECK_RINGS = tuple(rings for rings in FULL_GRIDS if rings != 64)
PRESSURE_KEYS = (*FULL_GRIDS, '192_half', 256)
# Keep the existing three throat scales. At the common middle throat,
# independently vary shape, exit angle and area ratio across the designs.
SCALED = {'sonic': ('round', 1., 0.), 'cone': ('cone', 4., 15.), 'slender': ('cone', 4., 7.5),
          'bell': ('bell', 9., 15.), 'wide': ('wide', 64., 15.)}
OTHER = {'round64': ('round', 64., 0.), 'bell4': ('bell', 4., 15.), 'bell25': ('bell', 25., 15.)}
for _ratio in (9, 25, 64):
  OTHER[f'cone{_ratio}'] = ('cone', float(_ratio), 15.)
  OTHER[f'slender{_ratio}'] = ('cone', float(_ratio), 7.5)
####
COMPACT = {f'roundM{int(round(mach*100))}': ('round', calc_area_mach_ratio(mach, 1.4), 0.)
           for mach in (1.36, 1.63, 2., 2.22)}
OTHER.update(COMPACT)
ALTITUDES_KM = (0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80)
# At sea level the 20:1 pressure point already belongs to the fixed sweep.
PRESSURE_RATIOS = (1.02, 1.1, 1.25, 1.5, 2., 3., 5., 8., 12., 30., 60., 100.)


def full_cases(march: AnnularSettings):
  """Include extra resolution checks for every external supersonic march."""
  for suite, height, case in _physical_cases(march):
    kn = case.ambient_knudsen
    if kn is not None and kn <= case.knudsen_limit and not isinstance(case.geometry, ConvergentNozzle):
      source = discharge(case)
      if (source.branch == 'supersonic'
          and (case.lip_slope or abs(source.pressure_Pa/case.ambient_pressure_Pa-1.) > 1.e-10)):
        case = case.with_pressure_checks()
      ####
    ####
    yield suite, height, case
  ####
####


def _physical_cases(march: AnnularSettings):
  """One row per physical source. Attach wind only where there is ambient mass."""
  sources, pressures = {}, set()
  for suite, point in study_cases():
    case = FullPlumeCase(
      case_id=point.case_id, geometry=point.geometry, gas=point.gas, total_pressure_Pa=point.total_pressure_Pa,
      total_temperature_K=point.total_temperature_K, ambient_pressure_Pa=point.ambient_pressure_Pa,
      ambient_temperature_K=point.ambient_temperature_K, march=march, verification_rings=CHECK_RINGS, unresolved_envelope=True,
      profile=RadialMixing(), mixing=PlumeMixing(crossflow_coefficient=1.),
    )
    yield 'original', None, case
    if suite == 'ratio' and case.case_id.endswith('-matched'):
      sources[case.case_id.removesuffix('-matched')] = case
    elif suite != 'ratio':
      pressures.add(case.ambient_pressure_Pa)
    ####
  ####
  for i in (1, 2, 3):
    ref = sources[f'T{i}-A2-G2']
    profiles = {**SCALED, **OTHER} if i == 2 else SCALED
    for key, (family, ratio, angle) in profiles.items():
      name = f'T{i}-{key}-G2'
      geom, wall = _contour(family, ref.geometry.throat, name, ratio, angle)
      base = FullPlumeCase.model_validate({
        **ref.model_dump(), 'case_id': name, 'family': family, 'geometry': geom, 'contour': wall,
      })
      sources[name] = base
      pe = design_exit(base).static_pressure_Pa
      conditions = {f'P{k}': pa for k, pa in enumerate(sorted(pressures, reverse=True), 1)}
      conditions.update(over=pe/.85, matched=pe, under=pe/1.2)
      for key, pa in conditions.items():
        yield 'contour', None, base.model_copy(update={'case_id': f'{name}-{key}', 'ambient_pressure_Pa': pa})
      ####
    ####
  ####
  for name, case in sources.items():
    yield 'vacuum', None, case.model_copy(update={'case_id': f'{name}-vacuum', 'ambient_pressure_Pa': 0.})
  ####
  # Use the same throat, gas and reservoir on every altitude track.
  aliases = {'A1': 'round4', 'A2': 'round', 'A3': 'round25'}
  for key in (*aliases, *SCALED, *OTHER):
    base = sources[f'T2-{key}-G2']
    if base.family == 'round':
      for npr in PRESSURE_RATIOS:
        yield 'reservoir', None, base.model_copy(update={
          'case_id': f'npr-{aliases.get(key, key)}-{npr:g}', 'ambient_pressure_Pa': 101325.,
          'total_pressure_Pa': 101325.*npr,
        })
      ####
    ####
    for height in ALTITUDES_KM:
      at = calculateAtmosphereStateFromGeopotentialAltitude(float(1000*height))
      if not at.is_valid:
        raise ValueError('Outside the standard atmosphere table')
      ####
      yield 'altitude', height, base.model_copy(update={
        'case_id': f'alt-{aliases.get(key, key)}-{height:02d}km', 'ambient_pressure_Pa': at.pressure_Pa,
        'ambient_temperature_K': at.temperature_K,
      })
    ####
  ####
####


def grouped_sources(march):
  groups = defaultdict(list)
  for suite, altitude, case in full_cases(march):
    e = design_exit(case)
    groups[case.lip_slope, e.gas.gamma, e.mach, case.ambient_pressure_Pa/e.static_pressure_Pa].append((suite, altitude, case))
  ####
  return groups.values()
####


def _round(value: Any) -> Any:
  if isinstance(value, dict):
    return {k: _round(v) for k, v in value.items()}
  ####
  if isinstance(value, (list, tuple)):
    return [_round(v) for v in value]
  ####
  return float(f'{value:.8g}') if isinstance(value, float) else value
####


def _source_columns(c, r, e, suite, height, name, group):
  return {
    'case_id': c.case_id, 'source_id': name, 'suite': suite, 'group': group, 'shape': 'curved' if c.crosswind_speed else 'straight',
    'nozzle': c.family, 'throat_m2': c.geometry.throat.area_m2, 'area_ratio': c.geometry.area_ratio,
    'lip_angle_deg': r['lip_angle_deg'], 'exit_diameter_m': e.diameter_m,
    'gamma': c.gas.gamma, 'reservoir_K': c.total_temperature_K, 'reservoir_Pa': c.total_pressure_Pa,
    'reservoir_to_ambient_ratio': c.total_pressure_Pa/c.ambient_pressure_Pa if c.ambient_pressure_Pa else None,
    'design_mach': e.design.mach, 'design_temperature_K': e.design.static_temperature_K,
    'design_speed_mps': e.design.velocity_mps, 'design_density_kgpm3': e.design.density_kgpm3,
    'design_mass_flow_kgps': e.design.mass_flow_rate_kgps,
    'geopotential_altitude_km': height, 'ambient_Pa': c.ambient_pressure_Pa, 'ambient_K': c.ambient_temperature_K,
    'crosswind_mps': c.crosswind_speed, 'wind_coupled': r['wind_coupled'], 'ambient_knudsen': c.ambient_knudsen,
    'crossflow_coefficient': c.mixing.crossflow_coefficient,
    'design_pressure_Pa': e.design.static_pressure_Pa,
    'discharge': e.branch, 'exit_pressure_Pa': e.pressure_Pa, 'exit_temperature_K': e.temperature_K,
    'exit_mach': e.mach, 'exit_speed_mps': e.speed_mps, 'exit_density_kgpm3': e.density_kgpm3,
    'exit_mass_flow_kgps': e.mass_flow_kgps,
    'source_digest_sha256': r['source_digest_sha256'],
    'net_thrust_N': e.thrust_N, 'exit_energy_W': e.energy_W, 'route': r['route'],
    'extent_status': r['stop'], 'stations': r['section_count'], 'regions': r['region_count'],
    'production_allowed': 'no',
  }
####


def _wind_control(flow):
  """Retain the previous forced-entrainment assumption beside each coupled endpoint."""
  from exhaust_plume.products.full_regions import dimensions

  if not (flow.end_m and flow.case.wind_speed):
    return None
  ####
  coefficient = .3
  try:
    control = with_crossflow(flow, coefficient)
  except SweepOverlapError:
    return {'coefficient': coefficient, 'stop': 'unresolved-sweep'}
  ####
  if control.end_m is None:
    raise ValueError('Incomplete entrainment control for '+flow.case.case_id)
  ####
  d = dimensions(control.sections)
  return {
    'coefficient': coefficient, 'stop': control.stop, 'plume_end_m': control.end_m, 'shock_end_m': control.shock_end_m,
    'axial_m': d.axial_reach_m, 'crosswind_drift_m': d.crosswind_drift_m, 'max_diameter_m': d.maximum_diameter_m,
    'volume_m3': d.volume_m3, 'relative_error_bound': max(1.e-11, control.audit.maximum_error),
  }
####


def _region_columns(regions):
  out = {}
  for r in regions:
    label = f"at_least_{100*r['mass_fraction']:g}pct"
    out[f'max_diameter_{label}_m'] = r['maximum_diameter_m']
    out[f'widest_{label}_at_m'] = r['widest_at_m']
    out[f'last_retained_{label}_m'] = r['last_arc_m']
    out[f'volume_{label}_m3'] = r['volume_m3']
    out[f'{label}_touches_last_section'] = r['touches_last_section']
  ####
  return out
####


def _row(flow, record, suite, height, name, group):
  c, r, e = flow.case, record, flow.core.source
  d = r['retained']
  row = {
    **_source_columns(c, r, e, suite, height, name, group),
    'uniform_atmosphere_caution': r['uniform_atmosphere_caution'],
    'low_temperature_caution': r['ranges']['temperature_K'][0] < 100.,
    'train_status': r['train_status'], 'complete_cells': r['wave_count'], 'shock_end_m': r['shock_end_m'],
    'extent_driver': '+'.join(r['extent_driver']), 'plume_end_m': r['plume_end_m'],
    'retained_length_m': d['path_length_m'], 'axial_m': d['axial_reach_m'], 'crosswind_drift_m': d['crosswind_drift_m'],
    'max_diameter_m': d['maximum_diameter_m'], 'volume_m3': d['volume_m3'],
    'relative_error_bound': max(1.e-11, flow.audit.maximum_error), 'max_curvature_radius': flow.audit.maximum_turn_radius_ratio,
  }
  for field in ('coefficient', 'stop', 'plume_end_m', 'shock_end_m', 'axial_m', 'crosswind_drift_m',
                'max_diameter_m', 'volume_m3', 'relative_error_bound'):
    row['control_'+field] = (r['wind_control'] or {}).get(field)
  ####
  for i, axis in enumerate('xyz'):
    row[f'{axis}_min_m'] = d['bounds_min_m'][i]
    row[f'{axis}_max_m'] = d['bounds_max_m'][i]
  ####
  row['maximum_core_knudsen'] = r['maximum_core_knudsen']
  row['mixing_profile'] = r['mixing_profile']
  row['threshold_scope'] = r['limits_apply_to'] if flow.end_m else None
  row.update(_region_columns(r['concentration_regions']))
  for share, item in r['exhaust_diameters'].items():
    row[f'max_diameter_carrying_{share}_m'] = item['maximum_m']
    row[f'tip_diameter_carrying_{share}_m'] = item['tip_m']
  ####
  for metric in ('max_temperature_difference_K', 'max_relative_speed_mps', 'max_exhaust_fraction'):
    row['final_'+metric] = (r['last_ring_extrema'] or {}).get(metric)
  ####
  for key in ('minimum_cells', 'maximum_cells', 'earliest_m', 'latest_m', 'relative_span'):
    row['decay_'+key] = (r['decay_range'] or {}).get(key)
  ####
  for grid in PRESSURE_KEYS:
    rings, divisor = (192, 2) if grid == '192_half' else (grid, 1)
    run = next((item for item in r['radial_checks']
                if item['rings'] == rings and item.get('step_divisor', 1) == divisor), {})
    row[f'stop_{grid}'] = run.get('stop')
    row[f'rejected_steps_{grid}'] = run.get('rejected_steps')
    row[f'last_reference_{grid}_m'] = run.get('last_station_m')
    row[f'cells_{grid}'] = run.get('cells')
    row[f'min_axial_mach_{grid}'] = run.get('minimum_axial_mach')
    row[f'flux_error_bound_{grid}'] = run.get('maximum_flux_error')
    row[f'candidate_shock_end_{grid}_m'] = run.get('coupled_candidate_m')
  ####
  limits = r['disturbance_limits']
  low, high = limits['last_supersonic_bracket_m'] or (None, None)
  row.update({k: value for k, value in limits.items() if k != 'last_supersonic_bracket_m'})
  row.update(sonic_bracket_start_m=low, sonic_bracket_end_m=high)
  for f in (.1, .05, .01):
    mark = next((v for v in r['dilution'] if v['exhaust_fraction'] == f), {})
    row[f'length_at_{100*f:g}pct_m'] = mark.get('arc_m')
    row[f'diameter_at_{100*f:g}pct_m'] = mark.get('diameter_m')
  ####
  for key, (lo, hi) in r['ranges'].items():
    row['min_'+key] = lo
    row['max_'+key] = hi
  ####
  return _round(row)
####


def _sensitivity(case):
  from exhaust_plume.models.plume.full_plume import solve_full_plume
  from exhaust_plume.products.full_regions import dimensions

  for knob, values in (
    ('wind_mps', (0., 25., 50., 100.)),
    ('shear_coefficient', (.04, .08)),
    ('crossflow_coefficient', (.15, .3, .6, 1.5)),
    ('core_radius_exponent', (.5, 1.5)),
    ('exhaust_fraction', (.005, .02)),
    ('temperature_difference_K', (2., 5.)),
    ('relative_speed_mps', (5., 10.)),
    ('radial_relaxation', (.125, .5)),
    ('nodes', (16, 64, 128)), ('tail_stations', (641, 1281)), ('rim_fraction', (.005, .02)), ('local_limits', (False,)), ('profile', ('uniform',)),
  ):
    for value in values:
      settings = case.model_dump()
      if knob == 'wind_mps':
        settings[knob] = (0., value, 0.)
      elif knob == 'tail_stations':
        settings[knob] = value
      elif knob == 'profile':
        settings['profile'] = None
      else:
        block = next(key for key in ('mixing', 'extent', 'march', 'profile') if knob in settings[key])
        settings[block][knob] = value
      ####
      c = FullPlumeCase.model_validate(settings)
      flow = solve_full_plume(c)
      if not flow.end_m:
        raise ValueError(f'Unfinished sensitivity calculation for {knob}={value}: {flow.stop}')
      ####
      d = dimensions(flow.sections)
      yield _round({
        'reference': case.case_id, 'changed_parameter': knob, 'value': value,
        'crosswind_mps': c.crosswind_speed, 'cells': flow.completed_cells, 'shock_end_m': flow.shock_end_m,
        'stop': flow.stop, 'extent_driver': '+'.join(flow.extent_driver), 'plume_end_m': flow.end_m,
        'axial_m': d.axial_reach_m, 'crosswind_drift_m': d.crosswind_drift_m, 'max_diameter_m': d.maximum_diameter_m,
        'volume_m3': d.volume_m3, **_region_columns([r.summary() for r in concentration_regions(flow)]), 'production_allowed': 'no',
      })
    ####
  ####
####


class FullStudy:
  """Keep the pressure trials for each dimensionless launch in one process."""

  def __init__(self, batch=None):
    self.example = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
    self.batches = [batch] if batch is not None else list(grouped_sources(self.example.march))
    self.pending = {case.case_id: (suite, height, case) for group in self.batches for suite, height, case in group}
    self.records, self.plots, self.rows, self.controls = [], [], [], []
    self.samples = {}
  ####

  def accept(self, name):
    from exhaust_plume.products._visual_full import full_preview, full_record, source_record
    from exhaust_plume.products.full_regions import sample_sr, sample_xyz, solve_full_plume
    from scripts.coverage_matrix import group_key

    suite, height, base = self.pending.pop(name)
    e = design_exit(base)
    pa = base.ambient_pressure_Pa
    ratio = e.static_pressure_Pa/pa if pa else None
    regime = 'matched' if ratio is not None and abs(ratio-1)<1.e-10 else 'underexpanded' if ratio is None or ratio > 1 else 'overexpanded'
    winds = (0., 1., 5., 50.) if suite == 'reservoir' else (0., 50.) if pa else (0.,)
    for speed in winds:
      shape = 'curved' if speed else 'straight'
      suffix = {0.: 'still', 1.: 'light', 5.: 'breeze', 50.: 'wind'}[speed]
      case = base.model_copy(update={'case_id': name+'-'+suffix, 'wind_mps': (0., speed, 0.)})
      key = group_key({'shape': shape, 'nozzle': case.family, 'gas': 'perfect', 'time': 'steady',
                       'ambient_pressure_Pa': pa, 'regime': regime, 'exit_to_ambient_pressure_ratio': ratio})
      group = '.'.join(key)
      try:
        flow = solve_full_plume(case)
      except SweepOverlapError:
        if not speed:
          raise
        ####
        # Keep the operating point in both denominators without exposing
        # ambiguous states, an outline, a wave count or an endpoint.
        source = discharge(case)
        record = source_record(case, source)
        config = record.pop('config')
        record.update(route='rejected', stop='unresolved-sweep', wind_coupled=False, section_count=0,
                      region_count=0, wave_count=None, cells=[], shock_end_m=None, plume_end_m=None)
        self.rows.append(_round(_source_columns(case, record, source, suite, height, name, group)))
        self.records.append(dict(_round(record), plot=None, config=config, suite=suite,
                                 height_km=height, source_id=name, group=group))
        continue
      ####
      s = flow.sections
      if len(s.arc_m) < 2 or not flow.end_m and flow.core.route != 'free':
        raise ValueError(f'Unfinished full-plume study for {case.case_id}')
      ####
      speed_sq = sum((u*s.layer_velocity_mps[-1]-w)**2 for u, w in zip(s.tangent[-1], case.wind_mps, strict=True))
      if flow.end_m and (s.layer_exhaust_fraction[-1] > case.extent.exhaust_fraction+1.e-10
                         or speed_sq > (case.extent.relative_speed_mps+1.e-8)**2
                         or abs(s.layer_temperature_K[-1]-case.ambient_temperature_K) > case.extent.temperature_difference_K+1.e-8):
        raise ValueError(f'Inconsistent endpoint for {case.case_id}')
      ####
      for k in (0, len(s.arc_m)//2, len(s.arc_m)-1):
        if (sample_xyz(flow, *s.center_m[k]) != sample_sr(flow, float(s.arc_m[k]), 0.)
            or sample_sr(flow, float(s.arc_m[k]), 1.000001*float(s.radius_m[k])) is not None):
          raise ValueError(f'Invalid ownership for {case.case_id} at {k}')
        ####
      ####
      if case.case_id == self.example.case_id:
        if case != self.example:
          raise ValueError('Review the CLI example and its matrix input')
        ####
        self.controls = list(_sensitivity(case))
      ####
      regions = concentration_regions(flow)
      record = full_record(flow, regions=regions)
      record['wind_control'] = _wind_control(flow)
      if flow.end_m:
        limits = record['last_ring_extrema']
        if (limits is None or limits['max_relative_speed_mps'] > case.extent.relative_speed_mps+1.e-8
            or limits['max_exhaust_fraction'] > case.extent.exhaust_fraction+1.e-10
            or limits['max_temperature_difference_K'] > case.extent.temperature_difference_K+1.e-8):
          raise ValueError(f'Unresolved local mixing endpoint for {case.case_id}')
        ####
      ####
      for check in record['radial_checks']:
        check['maximum_flux_error'] = max(check['maximum_flux_error'], 1.e-11)
      ####
      self.rows.append(_row(flow, record, suite, height, name, group))
      # The actual SI paths and balances above are checked separately. Share
      # samples only when the *dimensionless* display bytes agree exactly.
      plot = full_preview(flow, regions=regions)
      signature = (plot['geometry'], plot['concentration'], str(plot.get('pressure')), str(plot.get('temperature')))
      if signature not in self.samples:
        self.samples[signature] = len(self.plots)
        self.plots.append(plot)
      ####
      # Report bounds instead of platform-specific roundoff values.
      for key in ('mass', 'energy', 'momentum', 'exhaust'):
        record['audit'][key] = max(record['audit'][key], 1.e-11)
      ####
      del record['claim_limits']
      config = record.pop('config')
      self.records.append(dict(_round(record), plot=self.samples[signature], config=config,
                               suite=suite, height_km=height, source_id=name, group=group))
    ####
  ####

  def finish(self, groups):
    # Keep equal nondimensional launches in one worker. Iteration order
    # remains identical with one worker or several. Never reuse saved fits.
    pending = [[entry for entry in g if entry[2].case_id in self.pending] for g in self.batches]
    batches = [b for b in pending if b]
    count = min(len(batches), int(os.environ.get('PLUME_STUDY_WORKERS', min(os.cpu_count() or 1, 3))))
    if batches and count < 1:
      raise ValueError('PLUME_STUDY_WORKERS must be positive')
    ####
    for rows, records, plots, controls in _batch_outputs(batches, count):
      for rec in records:
        if rec['plot'] is not None:
          rec['plot'] += len(self.plots)
        ####
      ####
      self.rows.extend(rows)
      self.records.extend(records)
      self.plots.extend(plots)
      self.controls.extend(controls)
    ####
    self.pending.clear()
    if not self.controls or len(self.rows) != len({r['case_id'] for r in self.rows}):
      raise ValueError('Missing full plume controls or duplicate operating points')
    ####
    by_group = defaultdict(list)
    for r in self.rows:
      by_group[r['group']].append(r)
    ####
    for g in groups:
      members = by_group.pop(g['id'], [])
      n = len(members)
      complete = sum(r.get('plume_end_m') is not None and r['route'] != 'bulk' for r in members)
      bulk = sum(r['route'] == 'bulk' for r in members)
      windows = sum(r['route'] == 'free' for r in members)
      rejected = sum(r['route'] == 'rejected' for r in members)
      if complete+bulk+windows+rejected != n:
        raise ValueError('Inconsistent full-plume route counts')
      ####
      status = ('Unrun' if not n else 'Reached' if n == complete else 'Bulk' if n == bulk else 'Window' if n == windows
                else 'Rejected' if n == rejected else 'Mixed')
      g.update(full=status, full_attempts=n, full_outputs=complete, full_bulk=bulk, full_windows=windows, full_rejected=rejected,
               full_example=members[0]['case_id'] if members else '')
    ####
    if by_group:
      raise ValueError('Unmapped plume cases')
    ####
    return self.rows, self.records, self.plots, self.controls
  ####
####


def _batch_outputs(batches, count):
  if count > 1:
    with ProcessPoolExecutor(max_workers=count) as pool:
      yield from pool.map(_compute_batch, batches)
    ####
  else:
    yield from map(_compute_batch, batches)
  ####
####


def _compute_batch(batch):
  sub = FullStudy(batch)
  for name in tuple(sub.pending):
    sub.accept(name)
  ####
  return sub.rows, sub.records, sub.plots, sub.controls
####


def overview(runs, controls):
  """Compact operating-point index for the interactive roadmap."""
  keys = ('case_id', 'group', 'route', 'complete_cells', 'shock_end_m', 'plume_end_m', 'max_diameter_m', 'wind_coupled')
  return {'runs': [{key: row.get(key) for key in keys} for row in runs], 'controls': controls}
####


def _altitude_rows(runs):
  """Show how one fixed nozzle responds to the modeled atmosphere."""
  by_id = {r['case_id']: r for r in runs}

  def length(r, key):
    if r.get('plume_end_m') is None:
      return '—'
    ####
    x = r[key]
    return f"{x:.1f} m" if x < 1000 else f"{x/1000:.2f} km"
  ####

  for h in ALTITUDES_KM:
    key = f'alt-round-{h:02d}km-'
    a, b = by_id[key+'still'], by_id[key+'wind']
    status = {'bulk': 'Bulk', 'free': 'Window', 'rejected': 'Rejected'}.get(a['route'], str(a.get('complete_cells')))
    warn = ('cold' if a['low_temperature_caution'] or b['low_temperature_caution'] else '')
    if a['uniform_atmosphere_caution'] or b['uniform_atmosphere_caution']:
      warn = (warn+', ' if warn else '')+'scale'
    ####
    yield (f"| {h} | {a['ambient_Pa']:.6g} | {a['ambient_K']:.1f} | {status} "
           f"| [{length(a, 'plume_end_m')}](coverage/full.html#{key}still) | {length(a, 'max_diameter_m')} "
           f"| [{length(b, 'plume_end_m')}](coverage/full.html#{key}wind) | {length(b, 'max_diameter_m')} "
           f"| {length(b, 'crosswind_drift_m')} | {warn or '—'} |")
  ####
####


def roadmap_section(runs, controls):
  """Summarize the same cases shown by the full-plume explorer."""
  counts = Counter(r['route'] for r in runs)
  grid = []
  for nozzle, name in (('round', 'Round exit'), ('cone', 'Conical'), ('bell', 'Short bell'), ('wide', 'Wide bell')):
    for shape in ('straight', 'curved'):
      subset = [r for r in runs if r['nozzle'] == nozzle and r['shape'] == shape]
      c = Counter(r['route'] for r in subset)
      grid.append(f"| {name} | {shape} | {len(subset)} | {c['train']} | {c['matched']+c['subsonic']} | {c['bulk']} | {c['free']} | {c['rejected']} |")
    ####
  ####
  n = len(runs)
  unchoked = sum(r['route'] == 'subsonic' and r['discharge'] == 'unchoked' for r in runs)
  sonic = sum(r.get('train_status') == 'axial-sonic-limit' for r in runs)
  choked = sum(r.get('train_status') == 'sonic-exit' for r in runs)
  closed = sum(r.get('plume_end_m') is not None for r in runs)
  compared = sum(r.get('control_plume_end_m') is not None for r in runs)
  limited = sum(r['uniform_atmosphere_caution'] for r in runs if r.get('plume_end_m') is not None)
  cold = sum(r['low_temperature_caution'] for r in runs if r.get('plume_end_m') is not None)
  trains = [r for r in runs if r['route'] == 'train']
  variable = sum(r['decay_minimum_cells'] != r['decay_maximum_cells'] for r in trains)
  newly_disputed = sum(r['route'] != 'train' and all(r.get(f'stop_{n}') == 'pressure-oscillation-decayed'
                       for n in FULL_GRIDS[:3]) for r in runs)
  extra_stops = sum(r['route'] != 'train' and all(r.get(f'stop_{n}') == 'pressure-oscillation-decayed'
                    for n in FULL_GRIDS) for r in runs)
  fine_agree = sum(r['cells_192'] == r['cells_256'] for r in trains)
  spans = sorted(r['decay_relative_span'] for r in trains)
  widest = max(trains, key=lambda r: r['decay_relative_span'])
  middle = .5*(spans[(len(spans)-1)//2]+spans[len(spans)//2])
  failures = sum(any(r.get(f'stop_{n}') == 'nonphysical-state' for n in PRESSURE_KEYS) for r in runs)
  disputed = sum(r.get('train_status') == 'grid-disagreement' for r in runs)
  sample = [r for r in runs if r['source_id'] == 'T2-A2-G2-under']
  max_error = max(r['relative_error_bound'] for r in runs if r['route'] != 'rejected')
  lines = [
    '### Original sweep · Full plume dimensions and local gas properties',
    '',
    '[Compare nozzles and atmospheres](coverage/full.html) · [Operating data](coverage/full_plumes_v1.csv) · '
    '[Size guide](coverage/sizes.html) · [Compare still air and wind](coverage/full.html#T2-A2-G2-under-wind?pair=10) · [Gas by region](coverage/full_regions_v1.csv) · '
    '[Sensitivity](coverage/full_sensitivity_v1.csv) · [Methods and limits](full_plumes.md)',
    '',
    f"**{n:,} runs in {len({r['group'] for r in runs})} planning groups.** "
    f"{counts['train']} reach pressure decay after repeated cells. "
    f"{counts['matched']} have matched axial exits. Of the {counts['subsonic']} usable subsonic exits, "
    f"{unchoked} are unchoked and {counts['subsonic']-unchoked} follow a modeled internal shock. "
    f"{counts['bulk']} have a separate bulk estimate with unresolved shocks. "
    f"{counts['free']} only show a launch window. {counts['rejected']} turns fail the unique-section check.",
    '',
    '| Nozzle | Requested shape | Runs | Repeated cells | No external cells | Bulk estimate | Open window | Rejected |',
    '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |',
    *grid,
    '',
    f"All seven pressure trials reach decay in the repeated-cell column. In {variable} of those runs the count changes with resolution. "
    f"In {disputed} additional runs the grids disagree about reaching decay. In {sonic} the axial sonic guard stops the march. "
    "Both groups stay in the bulk column. Failed trial steps are retried at reduced spacing and counted per grid. "
    f"The remaining {choked} bulk runs start at a choked circular opening and use a separate expansion.",
    '',
    f"Refinement withdraws {newly_disputed} pressure endpoints that the first three grids would have reported. "
    f"This includes {extra_stops} that passed the first five. See the [pressure limits](coverage/pressure_limits.html) "
    "for the 192-ring half-step and 256-ring checks. "
    f"Of {len(trains)} surviving runs, {fine_agree} agree on count between the 192 and 256 ring grids at the original step factor. "
    f"The median spread in end distance across all seven trials is {middle:.1%} of the 64-ring length. "
    f"The largest spread is [{spans[-1]:.1%}](coverage/full.html#{widest['case_id']}). "
    f"In {failures} runs at least one grid stops on a nonphysical state. Candidate lengths and failed grids remain in the operating data. "
    "The observed range measures mesh sensitivity. It does not bound the physical error.",
    '',
    'Each positive-pressure case pairs still air and a 50 m/s crosswind. The sea-level reservoir study adds 1 and 5 m/s. '
    'In a rarefied atmosphere the wind row retains the straight launch only. '
    'A vacuum has no wind partner. A window reports its retained length and width without a plume endpoint.',
    '',
    f'**{closed:,} modeled endpoints** include the bulk estimates. After core transfer every mixed ring must meet all three limits of 1% exhaust by mass, '
    '10 K absolute temperature difference and 20 m/s speed relative to ambient. '
    f'{limited} of these estimates exceed a tenth of one atmospheric scale height in length or diameter. '
    f'Of the runs with endpoints, {cold} have ideal-gas temperatures below 100 K. These warnings can overlap. '
    'The model omits stratification and phase changes.',
    '',
    '| Example | Cells | Shock end | Thermal and speed limits | Mean 1% | Full path | Axial reach | Drift | Max 90% flow width | Max outer width |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    *[f"| [{r['shape']}](coverage/full.html#{r['case_id']}) | {r['complete_cells']} | {r['shock_end_m']:.2f} m "
      f"| {r['thermal_and_speed_m']:.2f} m | {r['length_at_1pct_m']:.2f} m | {r['plume_end_m']:.2f} m "
      f"| {r['axial_m']:.2f} m | {r['crosswind_drift_m']:.2f} m "
      f"| {r['max_diameter_carrying_90pct_m']:.2f} m | {r['max_diameter_m']:.2f} m |" for r in sample],
    '',
    'The example uses a 0.01 m² throat, an area ratio of 9, γ = 1.4 and a 2.0265 MPa, 800 K reservoir. '
    'The ambient is 14.45 kPa at 300 K. Distances to thresholds follow the curved or straight axis.',
    '',
    '#### Size at a specified concentration on the original 32-ring grid',
    '',
    'These widths and volumes include only the rings containing at least the stated percentage of exhaust by mass. '
    'Distance is the last occupied position along the path. The single broad rim also includes more dilute gas.',
    '',
    '| Minimum local exhaust | Still path | Still width | Still volume | 50 m/s path | Wind width | Wind volume |',
    '| ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    *[f"| {q}% | " + ' | '.join(
        f"{r[f'last_retained_at_least_{q}pct_m']:.2f} m | {r[f'max_diameter_at_least_{q}pct_m']:.2f} m "
        f"| {r[f'volume_at_least_{q}pct_m3']:,.2f} m³" for r in sample) + ' |' for q in (50, 10, 5, 1)],
    '',
    f"The [wind-tunnel comparisons](coverage/crosswind.html) support using the projected width for crosswind entrainment. "
    f"The axis still penetrates too far on average. In {compared} paired runs the explorer also shows the earlier 0.30 coefficient. "
    f"For this example the earlier assumption gives {sample[1]['control_plume_end_m']:.1f} m of path instead of {sample[1]['plume_end_m']:.1f} m. "
    "The difference measures model sensitivity, with no statistical confidence level.",
    '',
    '#### One fixed nozzle across altitude',
    '',
    'The same nozzle and reservoir now use the atmosphere table. Select a path length to inspect that run. '
    'Widths are maximum outer diameters. The 64-ring count is shown only after all seven trials reach pressure decay. '
    'Cold marks a temperature below 100 K. Scale marks dimensions above a tenth of a local scale height. '
    'Either caution can apply to just one member of the pair. Treat the large lengths as extrapolations.',
    '',
    '| km | Pa | K | Cells | Still path | Still width | 50 m/s path | Wind width | Drift | Caution |',
    '| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |',
    *_altitude_rows(runs),
    '',
    f"At every retained section the relative mass, exhaust, net momentum and total enthalpy errors are bounded by {max_error:.2g} "
    'after subtracting ambient imports. This checks the equations and implementation. '
    f"The {len(controls)} control runs vary wind, entrainment, core erosion, decay and endpoint thresholds. "
    'The [pressure comparison](coverage/pressure.html) finds errors in peak positions and amplitudes. '
    'The [mixing comparison](coverage/mixing.html) shows smaller errors on both still-air surveys with radial states. '
    'The [turning comparison](coverage/crosswind.html#sonic) places 15 of 45 measured sonic-jet locations outside the rim. '
    'Plume widths and distant dilution need independent measurements.',
    '',
  ]
  return [fill(line, width=96, break_on_hyphens=False, break_long_words=False) if len(line) > 190 and not line.startswith(('|', '[')) else line for line in lines]
####
