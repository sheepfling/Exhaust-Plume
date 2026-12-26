"""Full plume dimensions for the pressure, nozzle, discharge and wind studies."""

from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import radians, tan
import os
from pathlib import Path
from textwrap import fill
from typing import Any

from exhaust_plume.models.nozzle import AxisymmetricNozzleContour, NozzleGeometry
from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit
from exhaust_plume.models.shock_train import AnnularSettings
from exhaust_plume.util.atmosphere.pdas_atmosphere_interpolator import calculateAtmosphereStateFromGeopotentialAltitude
from scripts.coverage_probes import study_cases

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/products/visual_full_v1.json'
# Keep the existing three throat scales. At the common middle throat,
# independently vary shape, exit angle and area ratio across 16 designs.
SCALED = {'cone': ('cone', 4., 15.), 'slender': ('cone', 4., 7.5),
          'bell': ('bell', 9., 15.), 'wide': ('wide', 64., 15.)}
OTHER = {'round64': ('round', 64., 0.), 'bell4': ('bell', 4., 15.), 'bell25': ('bell', 25., 15.)}
for _ratio in (9, 25, 64):
  OTHER[f'cone{_ratio}'] = ('cone', float(_ratio), 15.)
  OTHER[f'slender{_ratio}'] = ('cone', float(_ratio), 7.5)
####
ALTITUDES_KM = (0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80)


def _contour(family, throat, name, ratio, angle):
  geometry = NozzleGeometry(geometry_id=name, throat=throat, exit_area_m2=throat.area_m2*ratio)
  if family == 'round':
    return geometry, None
  ####
  r = throat.equivalent_radius_m
  dr = geometry.exit_radius_m-r
  length = dr/tan(radians(angle))*(1 if family == 'cone' else .8)
  rise = {'cone': (0., 1.), 'bell': (0., .46, .82, 1.), 'wide': (0., .47, .834, 1.)}[family]
  wall = AxisymmetricNozzleContour(
    geometry_id=name, x_stations_m=tuple(length*i/(len(rise)-1) for i in range(len(rise))),
    wall_radii_m=tuple(r+t*dr for t in rise),
  )
  return geometry, wall
####


def full_cases(march: AnnularSettings):
  """One row per physical source. Attach wind only where there is ambient mass."""
  sources, pressures = {}, set()
  for suite, point in study_cases():
    case = FullPlumeCase(
      case_id=point.case_id, geometry=point.geometry, gas=point.gas, total_pressure_Pa=point.total_pressure_Pa,
      total_temperature_K=point.total_temperature_K, ambient_pressure_Pa=point.ambient_pressure_Pa,
      ambient_temperature_K=point.ambient_temperature_K, march=march, verification_rings=(32, 96), unresolved_envelope=True,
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


def _row(flow, record, suite, height, name, group):
  c, r, e = flow.case, record, flow.core.source
  d = r['retained']
  row = {
    'case_id': c.case_id, 'source_id': name, 'suite': suite, 'group': group, 'shape': 'curved' if c.wind_speed else 'straight',
    'nozzle': c.family, 'throat_m2': c.geometry.throat.area_m2, 'area_ratio': c.geometry.area_ratio,
    'lip_angle_deg': r['lip_angle_deg'], 'exit_diameter_m': e.diameter_m,
    'gamma': c.gas.gamma, 'reservoir_K': c.total_temperature_K, 'reservoir_Pa': c.total_pressure_Pa,
    'geopotential_altitude_km': height, 'ambient_Pa': c.ambient_pressure_Pa, 'ambient_K': c.ambient_temperature_K,
    'crosswind_mps': c.wind_speed, 'wind_coupled': r['wind_coupled'], 'ambient_knudsen': c.ambient_knudsen,
    'uniform_atmosphere_caution': r['uniform_atmosphere_caution'], 'design_pressure_Pa': e.design.static_pressure_Pa,
    'discharge': e.branch, 'exit_pressure_Pa': e.pressure_Pa, 'exit_temperature_K': e.temperature_K,
    'exit_mach': e.mach, 'exit_density_kgpm3': e.density_kgpm3, 'exit_mass_flow_kgps': e.mass_flow_kgps,
    'low_temperature_caution': r['ranges']['temperature_K'][0] < 100.,
    'source_digest_sha256': r['source_digest_sha256'],
    'net_thrust_N': e.thrust_N, 'exit_energy_W': e.energy_W, 'route': r['route'],
    'train_status': r['train_status'], 'complete_cells': r['wave_count'], 'shock_end_m': r['shock_end_m'],
    'extent_status': r['stop'], 'extent_driver': '+'.join(r['extent_driver']), 'plume_end_m': r['plume_end_m'],
    'retained_length_m': d['path_length_m'], 'axial_m': d['axial_reach_m'], 'crosswind_drift_m': d['crosswind_drift_m'],
    'max_diameter_m': d['maximum_diameter_m'], 'volume_m3': d['volume_m3'],
    'stations': r['section_count'], 'regions': r['region_count'],
    'relative_error_bound': max(1.e-11, flow.audit.maximum_error), 'max_curvature_radius': flow.audit.maximum_turn_radius_ratio,
  }
  for i, axis in enumerate('xyz'):
    row[f'{axis}_min_m'] = d['bounds_min_m'][i]
    row[f'{axis}_max_m'] = d['bounds_max_m'][i]
  ####
  row['maximum_core_knudsen'] = r['maximum_core_knudsen']
  for grid in (32, 64, 96):
    run = next((item for item in r['radial_checks'] if item['rings'] == grid), {})
    row[f'stop_{grid}'] = run.get('stop')
    row[f'cells_{grid}'] = run.get('cells')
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
  row['production_allowed'] = 'no'
  return _round(row)
####


def _sensitivity(case, reference):
  from exhaust_plume.models.plume.full_plume import solve_full_plume
  from exhaust_plume.products.full_regions import dimensions

  for knob, values in (
    ('wind_mps', (0., 25., 50., 100.)),
    ('shear_coefficient', (.04, .08)),
    ('crossflow_coefficient', (.15, .6)),
    ('core_radius_exponent', (.5, 1.5)),
    ('exhaust_fraction', (.005, .02)),
    ('temperature_difference_K', (2., 5.)),
    ('relative_speed_mps', (5., 10.)),
    ('radial_relaxation', (.125, .5)),
  ):
    for value in values:
      settings = case.model_dump()
      if knob == 'wind_mps':
        settings[knob] = (0., value, 0.)
      else:
        block = next(key for key in ('mixing', 'extent', 'march') if knob in settings[key])
        settings[block][knob] = value
      ####
      c = FullPlumeCase.model_validate(settings)
      flow = solve_full_plume(c, reference=reference if knob != 'radial_relaxation' else None)
      d = dimensions(flow.sections)
      yield _round({
        'reference': case.case_id, 'changed_parameter': knob, 'value': value,
        'crosswind_mps': c.wind_speed, 'cells': flow.completed_cells, 'shock_end_m': flow.shock_end_m,
        'stop': flow.stop, 'extent_driver': '+'.join(flow.extent_driver), 'plume_end_m': flow.end_m,
        'axial_m': d.axial_reach_m, 'crosswind_drift_m': d.crosswind_drift_m, 'max_diameter_m': d.maximum_diameter_m,
        'volume_m3': d.volume_m3, 'production_allowed': 'no',
      })
    ####
  ####
####


class FullStudy:
  """Consume the existing annular profiles in place and compute the other sources once."""

  def __init__(self, batch=None):
    self.example = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True)
    self.batches = [batch] if batch is not None else list(grouped_sources(self.example.march))
    self.pending = {case.case_id: (suite, height, case) for group in self.batches for suite, height, case in group}
    self.records, self.plots, self.rows, self.controls = [], [], [], []
    self.samples = {}
  ####

  def accept(self, name, reference=None):
    from exhaust_plume.products._visual_full import full_preview, full_record
    from exhaust_plume.products.full_regions import sample_sr, sample_xyz, solve_full_plume
    from scripts.coverage_matrix import group_key

    suite, height, base = self.pending.pop(name)
    e = design_exit(base)
    pa = base.ambient_pressure_Pa
    ratio = e.static_pressure_Pa/pa if pa else None
    regime = 'matched' if ratio is not None and abs(ratio-1)<1.e-10 else 'underexpanded' if ratio is None or ratio > 1 else 'overexpanded'
    for speed in ((0., 50.) if pa else (0.,)):
      shape, suffix = ('curved', 'wind') if speed else ('straight', 'still')
      case = base.model_copy(update={'case_id': name+'-'+suffix, 'wind_mps': (0., speed, 0.)})
      flow = solve_full_plume(case, reference=reference)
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
        self.controls = list(_sensitivity(case, reference))
      ####
      key = group_key({'shape': shape, 'nozzle': case.family, 'gas': 'perfect', 'time': 'steady',
                       'ambient_pressure_Pa': pa, 'regime': regime, 'exit_to_ambient_pressure_ratio': ratio})
      group = '.'.join(key)
      record = full_record(flow)
      for check in record['radial_checks']:
        check['maximum_flux_error'] = max(check['maximum_flux_error'], 1.e-11)
      ####
      self.rows.append(_row(flow, record, suite, height, name, group))
      # The actual SI paths and balances above are checked separately. Share
      # samples only when the *dimensionless* display bytes agree exactly.
      plot = full_preview(flow)
      signature = (plot['geometry'], str(plot.get('pressure')), str(plot.get('temperature')))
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
        rec['plot'] += len(self.plots)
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
      complete = sum(r['plume_end_m'] is not None and r['route'] != 'bulk' for r in members)
      bulk = sum(r['route'] == 'bulk' for r in members)
      windows = sum(r['route'] == 'free' for r in members)
      status = ('Unrun' if not n else 'Reached' if n == complete else 'Bulk' if n == bulk else 'Window' if n == windows else 'Mixed')
      g.update(full=status, full_attempts=n, full_outputs=complete, full_bulk=bulk, full_windows=windows,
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
  return {'runs': [{key: row[key] for key in keys} for row in runs], 'controls': controls}
####


def roadmap_section(runs, controls):
  """Summarize the same cases shown by the full-plume explorer."""
  counts = Counter(r['route'] for r in runs)
  grid = []
  for nozzle, name in (('round', 'Round exit'), ('cone', 'Conical'), ('bell', 'Short bell'), ('wide', 'Wide bell')):
    for shape in ('straight', 'curved'):
      subset = [r for r in runs if r['nozzle'] == nozzle and r['shape'] == shape]
      c = Counter(r['route'] for r in subset)
      grid.append(f"| {name} | {shape} | {len(subset)} | {c['train']} | {c['matched']+c['subsonic']} | {c['bulk']} | {c['free']} |")
    ####
  ####
  n = len(runs)
  closed = sum(r['plume_end_m'] is not None for r in runs)
  limited = sum(r['uniform_atmosphere_caution'] for r in runs if r['plume_end_m'] is not None)
  cold = sum(r['low_temperature_caution'] for r in runs if r['plume_end_m'] is not None)
  variable = sum(len({r[f'cells_{n}'] for n in (32, 64, 96)}) > 1 for r in runs if r['route'] == 'train')
  disputed = sum(r['train_status'] == 'grid-disagreement' for r in runs)
  sample = [r for r in runs if r['source_id'] == 'T2-A2-G2-under']
  max_error = max(r['relative_error_bound'] for r in runs)
  lines = [
    '### First goal · Full plume dimensions and local gas properties',
    '',
    '[Compare nozzles and atmospheres](coverage/full.html) · [Operating data](coverage/full_plumes_v1.csv) · '
    '[Sensitivity](coverage/full_sensitivity_v1.csv) · [Methods and limits](full_plumes.md)',
    '',
    f"**{n:,} runs in {len({r['group'] for r in runs})} planning groups.** "
    f"{counts['train']} reach pressure decay after repeated cells. "
    f"{counts['matched']} have matched axial exits and {counts['subsonic']} have subsonic exits. "
    f"{counts['bulk']} have a separate bulk estimate with unresolved shocks. "
    f"{counts['free']} only show a launch window.",
    '',
    '| Nozzle | Requested shape | Runs | Repeated cells | No external cells | Bulk estimate | Open window |',
    '| --- | --- | ---: | ---: | ---: | ---: | ---: |',
    *grid,
    '',
    f"All three grids reach decay in the repeated-cell column. In {variable} of those runs, the count varies between 32, 64 and 96 rings. "
    f"In {disputed} additional runs the grids disagree about reaching decay. Those rows stay in the bulk column.",
    '',
    'Each positive-pressure case pairs still air and a 50 m/s crosswind. In a rarefied atmosphere the wind row retains the straight launch only. '
    'A vacuum has no wind partner. A window reports its retained length and width without a plume endpoint.',
    '',
    f'**{closed} modeled endpoints** include the bulk estimates. All require a fully mixed section with at most 1% exhaust by mass, '
    '10 K absolute temperature difference and 20 m/s speed relative to ambient. '
    f'{limited} of these estimates exceed a tenth of one atmospheric scale height in length or diameter. '
    f'Of the runs with endpoints, {cold} have ideal-gas temperatures below 100 K. These warnings can overlap. '
    'The model omits stratification and phase changes.',
    '',
    '| Example | Cells | Shock end | Thermal and speed limits | 10% exhaust | 5% exhaust | 1% exhaust | Axial reach | Drift | Max width |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    *[f"| [{r['shape']}](coverage/full.html#{r['case_id']}) | {r['complete_cells']} | {r['shock_end_m']:.2f} m "
      f"| {r['thermal_and_speed_m']:.2f} m | {r['length_at_10pct_m']:.2f} m | {r['length_at_5pct_m']:.2f} m | {r['length_at_1pct_m']:.2f} m "
      f"| {r['axial_m']:.2f} m | {r['crosswind_drift_m']:.2f} m | {r['max_diameter_m']:.2f} m |" for r in sample],
    '',
    'The example uses a 0.01 m² throat, an area ratio of 9, γ = 1.4 and a 2.0265 MPa, 800 K reservoir. '
    'The ambient is 14.45 kPa at 300 K. Distances to thresholds follow the curved or straight axis.',
    '',
    f"At every retained section the relative mass, exhaust, net momentum and total enthalpy errors are bounded by {max_error:.2g} "
    'after subtracting ambient imports. This checks the equations and implementation. '
    f"The {len(controls)} control runs vary wind, entrainment, core erosion, decay and endpoint thresholds. "
    'The [pressure comparison](coverage/pressure.html) finds errors in peak positions and amplitudes. '
    'Trajectories, spread and dilution still need independent measurements.',
    '',
  ]
  return [fill(line, width=96, break_on_hyphens=False) if len(line) > 190 and not line.startswith(('|', '[')) else line for line in lines]
####
