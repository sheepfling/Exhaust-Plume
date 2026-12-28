"""Pressure and full-region alternatives for moderate pressure mismatches in the nozzle atlas."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from math import isclose, sqrt
import os
from pathlib import Path

from scipy.constants import g

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import SweepOverlapError, _couple, coupled_decay_distance
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products._visual_full import inventory_rows
from exhaust_plume.products.plume_concentration import concentration_regions
from scripts import coverage_gas as gas, mixed_trials as trials
from scripts.coverage_adjustment import audited_parts
from scripts.coverage_full import _round, _source_columns
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_recovery import RECOVERY
from scripts.coverage_resolution import TRIALS, trial_case
from scripts.coverage_sections import TOLERANCE

OUTPUT = COVERAGE/'mixed_shapes_v1.json'
PRESSURE = COVERAGE/'mixed_trials_v1.csv'
REGIONS = COVERAGE/'mixed_regions_v1.csv'
TRANSFERS = COVERAGE/'mixed_handoffs_v1.csv'
COMPARISON = COVERAGE/'mixed_comparison_v1.csv'
THERMAL = COVERAGE/'mixed_temperatures_v1.csv'
SUPPLY = COVERAGE/'supply.html'
MIXING = COVERAGE/'mixed_limits_v1.csv'


def launches(plan):
  """Select by discharge and physical conditions, including tilted matched exits."""
  setting = plan['atlas']
  low, high = setting['ratio']
  names = set()
  for suite, alt, source in gas.anchor_cases():
    if (source.gas.gamma != setting['gamma'] or source.total_temperature_K != setting['temperature_K']
        or source.total_pressure_Pa != setting['reservoir_Pa'] or source.geometry.throat.area_m2 != setting['throat_m2']
        or source.march.rings != 64 or source.wind_speed or source.case_id in names):
      raise ValueError('Unexpected anchor '+source.case_id)
    ####
    kn = source.ambient_knudsen
    if kn is None or kn > source.knudsen_limit:
      continue
    ####
    e = discharge(source)
    ratio = e.pressure_Pa/source.ambient_pressure_Pa
    if (e.branch == 'supersonic' and low <= ratio <= high
        and (abs(ratio-1.) > 1.e-10 or source.lip_slope)):
      names.add(source.case_id)
      scale = max(1, round(sqrt(e.mach**2-1.)))
      yield suite, alt, source, scale, plan
    ####
  ####
  if len(names) != setting['launches']:
    raise ValueError('Incorrect number of mixed launches')
  ####
####


def admitted(results, section):
  """Each radial, outlet, handoff and step check is independent of the retained field."""
  tags = ['radial-'+str(n) for n in section['rings']]+[r[0] for r in section['changes']]
  if list(results) != tags:
    raise ValueError('Incomplete or repeated mixed-flow trials')
  ####
  if any(r['stop'] != trials.DECAY for r in results.values()):
    return 'incomplete-pressure'
  ####
  if any(r['caution'] for r in results.values()):
    return 'local-pressure-gain'
  ####
  return 'conditional'
####


def _field(cfg, core, suite, altitude, name, controls) -> dict:
  """Audit each aligned resolution. Keep all regions and gas on the finest one."""
  if discharge(cfg) != core.source or core.route != 'train':
    raise ValueError('Invalid pressure field for '+name)
  ####
  checks = []
  for trial in TRIALS[-3:]:
    c = trial_case(cfg, *trial).model_copy(update={'case_id': cfg.case_id})
    try:
      flow = _couple(c, core)
    except SweepOverlapError:
      if not c.wind_speed:
        raise
      ####
      return dict(status='overlap', trial_nodes=trial[1])
    ####
    err, parts = audited_parts(flow)
    if err > controls['flux_limit'] or not flow.shock_end_m:
      raise ValueError('Unclosed mixed-flow field at '+name)
    ####
    regions = concentration_regions(flow)
    checks.append(dict(nodes=trial[1], stations=trial[2], flux_bound=err, sizes=gas._measure(flow, regions)))
  ####
  if c != cfg:
    raise ValueError('Incorrect retained resolution for '+name)
  ####
  record, extra = gas.resolved_record(flow, regions, strict_rims=True)
  if (record['source_digest_sha256'] != canonical_digest(cfg) or not record['wave_count']
      or len(extra['cycles'] or []) != len(core.cells) or len(parts) != 5):
    raise ValueError('Invalid mixed-flow gas or pressure count at '+name)
  ####
  row = _source_columns(cfg, record, core.source, suite, altitude, name, 'mixed')
  row.update(shock_end_m=flow.shock_end_m, complete_cells=len(core.cells),
             uniform_atmosphere_caution=record['uniform_atmosphere_caution'],
             low_temperature_caution=record['ranges']['temperature_K'][0] < 100.)
  return dict(status='conditional', row=_round(row), parts=_round(list(inventory_rows(record))),
              checks=checks, **extra)
####


def evaluate(job):
  """Use a single pressure calculation across winds. Never replace a failed trial."""
  _, _, source, scale, plan = job
  setting = plan['atlas']
  results = {}
  retained = None
  for label, case in trials.cases(source, setting, scale):
    result, core = trials.pressure(case, plan)
    results[label] = result
    if label == 'radial-'+str(setting['field_rings']):
      retained = case, core
    ####
  ####
  return materialize(job, results, retained)
####


def materialize(job, results, retained, *, winds=gas.WINDS):
  """Couple the retained pressure field only after all pressure gates pass."""
  suite, altitude, source, scale, plan = job
  setting = plan['atlas']
  if [w for w, _ in gas.WINDS] != setting['winds_mps']:
    raise ValueError('Unexpected reference wind setting')
  ####
  status = admitted(results, setting)
  fields = []
  if status == 'conditional':
    if not retained or not retained[1]:
      raise ValueError('Missing representative pressure field for '+source.case_id)
    ####
    config, pressure = retained
    for speed, suffix in winds:
      name = source.case_id+'-'+suffix
      data = _field(trials.wind_case(config, speed), pressure, suite, altitude, name, plan['controls'])
      if data['status'] == 'conditional':
        trial = results['radial-'+str(config.march.rings)]
        end = coupled_decay_distance(trials.wind_case(config, speed), config.march.rings, trial['grid']['reference_decay_m'])
        if not isclose(end, data['row']['shock_end_m'], rel_tol=1.e-7):
          raise ValueError('Inconsistent pressure length at '+name)
        ####
      ####
      fields.append(data)
    ####
  ####
  return dict(source=source.case_id, digest=canonical_digest(source), protocol=plan['digest'],
              scale=scale, status=status, trials=results, winds=fields)
####



def pressure_row(source, label, cfg, result, plan):
  """Include incomplete calculations without inventing their missing fluxes or geometry."""
  if result['input_sha256'] != canonical_digest(cfg) or result['settings'] != cfg.march.model_dump(mode='json'):
    raise ValueError('Trial belongs to a different source at '+source.case_id)
  ####
  m, s, limits = cfg.march, result['stop'], plan['controls']
  grid = result.get('grid', {})
  q, path = grid.get('mixed', {}), result.get('path_m')
  allowed = {trials.DECAY, 'axial-sonic-limit', 'nonphysical-state', 'max-cell-limit', 'step-limit'}
  if (s == trials.DECAY) != bool(path) or (s in allowed) != bool(grid):
    raise ValueError('Inconsistent result or pressure path')
  ####
  if grid:
    if (s != grid['stop'] or m.rings != grid['rings'] or grid['cells'] < 0
        or not 0. <= grid['maximum_flux_error'] <= limits['flux_limit']
        or not 0. <= q['maximum_flux_error'] <= limits['flux_limit']
        or not 0. <= q['maximum_local_enthalpy_deviation'] <= limits['local_enthalpy_limit']
        or not 0. <= q['stationary_residual'] <= limits['stationarity_limit']
        or not q['minimum_outgoing_axial_mach'] > limits['minimum_buffer_Mx']
        or (grid['reference_decay_m'] is not None) != bool(path)
        or not 0. <= result['local_stagnation_excess'] < float('inf')
        or result['caution'] != (result['local_stagnation_excess'] > limits['local_stagnation_caution'])
        or (grid['cells'] and not result['maximum_cycle_change'] <= limits['cycle_gain_limit'])):
      raise ValueError('Invalid pressure evidence at '+source.case_id)
    ####
    if path:
      if grid['cells'] < limits['persistence'] or len(path) != 2:
        raise ValueError('Missing weak cycles or pressure paths')
      ####
      for arc, (wind, _) in zip(path, gas.WINDS, strict=True):
        if not 0. < arc <= grid['reference_decay_m'] or not isclose(
            arc, coupled_decay_distance(trials.wind_case(cfg, wind), m.rings, grid['reference_decay_m']), rel_tol=1.e-9):
          raise ValueError('Incorrect coupled pressure distance')
        ####
      ####
    ####
  elif trials._refusal(ValueError(result['reason'])) != s:
    raise ValueError('Unexpected refusal')
  ####
  e = discharge(cfg)
  continuation = {}
  if 'march_extension' in plan or 'restart' in plan:
    continuation = dict(accepted_steps=result.get('accepted_steps'),
                        earlier_completed_cycles=result.get('earlier_completed_cycles'), max_steps=m.max_steps)
    if 'first_steps' in plan.get('march_extension', {}):
      continuation['initial_completed_cycles'] = result.get('initial_completed_cycles')
    ####
  ####
  return _round(dict(
    source_id=source.case_id, trial=label, input_sha256=result['input_sha256'], gamma=cfg.gas.gamma,
    nozzle=cfg.family, area_ratio=cfg.geometry.area_ratio, ambient_Pa=cfg.ambient_pressure_Pa,
    exit_to_ambient=e.pressure_Pa/cfg.ambient_pressure_Pa, exit_mach=e.mach, rings=m.rings, march_cfl=m.cfl,
    handoff_D=m.mixed_handoff_diameters, buffer_D=m.buffer_diameters, axial_refinement=m.axial_refinement,
    stop=s, reason=result.get('reason'), completed_cycles=grid.get('cells'),
    still_decay_m=path[0] if path else None, wind_decay_m=path[1] if path else None,
    minimum_axial_mach=grid.get('minimum_axial_mach'), iterations=q.get('iterations'),
    subsonic_stations=q.get('subsonic_stations'), minimum_outgoing_axial_mach=q.get('minimum_outgoing_axial_mach'),
    stationary_residual=q.get('stationary_residual'),
    maximum_flux_error=max(q['maximum_flux_error'], grid['maximum_flux_error']) if grid else None,
    local_enthalpy_error=q.get('maximum_local_enthalpy_deviation'),
    local_stagnation_excess=result.get('local_stagnation_excess'), maximum_cycle_change=result.get('maximum_cycle_change'),
    caution=result.get('caution'), production_allowed='no', **continuation))
####


def _profile(cfg, batch, decisions, columns, wind, regions, transfers):
  """Use exactly the same bands, normal disks and gas accounting as the primary comparison."""
  from scripts import coverage_pairs as pairs

  row, checks = batch['row'], batch['checks']
  speed, suffix = wind
  name = row['source_id']
  if (canonical_digest(cfg) != row['source_digest_sha256'] or cfg.case_id != row['case_id']
      or name != decisions[0]['source_id']+'-'+suffix or row['crosswind_mps'] != speed
      or row['route'] != 'train' or row['extent_status'] != 'mixed-to-thresholds'
      or [(g['nodes'], g['stations']) for g in checks] != [g[1:] for g in TRIALS[-3:]]
      or not batch['occupied'] or len(batch['parts']) != len(batch['contents'])
      or any(r['source_digest_sha256'] != row['source_digest_sha256'] for r in batch['parts'])):
    raise ValueError('Wrong plume field at '+name)
  ####
  measures = [None, *(c['sizes'] for c in checks)]
  vectors = gas.region_vectors(batch['parts'], measures, row)
  hierarchy = dict(batch, measures=measures)
  ledger, faces = [], []
  readings, cells, portions = gas.region_tables(hierarchy, vectors, ledger, faces)
  bound = max(*(c['flux_bound'] for c in checks), *batch['state_errors'].values(),
              *(f[k] for f in faces for k in gas.BALANCES))
  if (not 0. <= bound <= columns['controls']['flux_limit'] or not batch['plot_error_width'] <= TOLERANCE
      or len(cells) != row['complete_cells']):
    raise ValueError('Invalid gas balance or section preview at '+name)
  ####
  for target, rows in ((regions, ledger), (transfers, faces)):
    target.extend(dict(reference_id=name, wind_mps=speed, production_allowed='no', **entry) for entry in rows)
  ####
  # Carry explicit trial identities. All four sensitivity trials use
  # 16 rings, but represent independent modifications of the baseline.
  path_key = suffix+'_decay_m'
  evidence = [[d['rings'], d['trial'], d['stop'], d['completed_cycles'], d[path_key]] for d in decisions]
  settings = columns['atlas']
  controls = [(n, 'radial-'+str(n)) for n in settings['rings']]+[(n, tag) for tag, n, _ in settings['changes']]
  primary = settings['rings'].index(settings['field_rings'])
  item = dict(readings=readings, cells=cells, portions=portions, trials=evidence, sections=batch['sections'],
              rimError=batch['plot_error_width'], balance=bound)
  counts, ends = [v[3] for v in evidence], [v[4] for v in evidence]
  values = dict(row, input_digest_sha256=row['source_digest_sha256'], train_status=trials.DECAY,
                decay_minimum_cells=min(counts), decay_maximum_cells=max(counts),
                decay_earliest_m=min(ends), decay_latest_m=max(ends), maximum_core_knudsen=batch['core_knudsen'])
  result: dict = {k: values[k] for k in pairs.KEYS}
  result.update(guide_id=name, reference_diameter_m=discharge(cfg).diameter_m, knudsen_limit=cfg.knudsen_limit,
                frame_id=cfg.frame_id, extent_status=row['extent_status'],
                scale_height_m=cfg.ambient_gas.specific_gas_constant_JpkgK*cfg.ambient_temperature_K/g,
                mixed_handoff_diameters=cfg.march.mixed_handoff_diameters, mixed_rings=cfg.march.rings,
                mixing_checks=checks, input=cfg.model_dump(mode='json'))
  # The archive also carries dimensional handoff data and the original discharge
  # evaluated at the retained ring count, including the small effect of lip angle.
  result.update(discharge_data={k: values[k] for k in ('wind_coupled', 'exit_density_kgpm3', 'net_thrust_N',
                                                        'exit_energy_W', 'design_mass_flow_kgps')},
                cell_transfers=[cell[2] for cell in cells],
                minimum_axial_mach=decisions[primary]['minimum_axial_mach'],
                minimum_outgoing_axial_mach=decisions[primary]['minimum_outgoing_axial_mach'])
  return pairs.retained(name, values, item, result, controls, primary)
####


def wind_pressure_row(source, tag, cfg, result, plan, winds):
  """Attach each extra distance to the same pressure endpoint and radial grid."""
  decision = pressure_row(source, tag, cfg, result, plan)
  for speed, suffix in winds:
    if (speed, suffix) not in gas.WINDS:
      end = result.get('grid', {}).get('reference_decay_m')
      decision[suffix+'_decay_m'] = (_round(coupled_decay_distance(trials.wind_case(cfg, speed), cfg.march.rings, end))
                                     if end is not None else None)
    ####
  ####
  return decision
####


def pack(job, batch, rows, regions, transfers, *, winds=gas.WINDS) -> dict:
  """Rebuild each trial identity and apply the planned release conditions."""
  _, _, source, scale, plan = job
  if (batch['protocol'] != plan['digest'] or batch['digest'] != canonical_digest(source)
      or batch['source'] != source.case_id or batch['scale'] != scale
      or batch['status'] != admitted(batch['trials'], plan['atlas'])):
    raise ValueError('Changed mixed study input or admission at '+source.case_id)
  ####
  inputs = dict(trials.cases(source, plan['atlas'], scale))
  decisions = [wind_pressure_row(source, tag, cfg, batch['trials'][tag], plan, winds) for tag, cfg in inputs.items()]
  rows.extend(decisions)
  accepted = batch['status'] == 'conditional'
  if len(batch['winds']) != (len(winds) if accepted else 0):
    raise ValueError('Unexpected conditional geometry at '+source.case_id)
  ####
  profiles = {}
  field = inputs['radial-'+str(plan['atlas']['field_rings'])]
  for i, item in enumerate(batch['winds']):
    speed = int(winds[i][0])
    if item['status'] == 'conditional':
      case = trials.wind_case(field, speed)
      profiles[speed] = _profile(case, item, decisions, plan, winds[i], regions, transfers)
    elif not speed or item['status'] != 'overlap':
      raise ValueError('Unexpected coupled stop')
    ####
  ####
  if any([v[2:] for v in profiles[0]['cycles']] != [v[2:] for v in profile['cycles']] for profile in profiles.values()):
    raise ValueError('Wind changed the pressure solution')
  ####
  return dict(status=batch['status'], scale=scale, trials=decisions, fields=profiles)
####


def limit_rows(batch):
  """Keep the three independently located crossing stations of every accepted field."""
  for record in batch['winds']:
    if record['status'] != 'conditional':
      continue
    ####
    source = record['row']
    whole = next(p for p in record['parts'] if p['part'] == 'retained')
    recovery = record['recovery']
    if len(recovery) != 4 or any(len(loc) != 4 for loc in recovery[:3]):
      raise ValueError('Incomplete gas recovery positions')
    ####
    limits = {key+'_m': loc[0] for key, loc in zip(RECOVERY, recovery[:3], strict=True)}
    if not all(0. < x <= whole['end_m'] for x in limits.values()) or max(limits.values()) != whole['end_m']:
      raise ValueError('Mixing endpoints do not explain the retained length')
    ####
    yield dict(case_id=source['case_id'], input_sha256=source['source_digest_sha256'],
               crosswind_mps=source['crosswind_mps'], gamma=source['gamma'], reservoir_K=source['reservoir_K'],
               **limits, full_path_m=whole['end_m'], production_allowed='no')
  ####
####


def _mixing_limits(decisions):
  from scripts import coverage_mixed_supplies as other

  sources = (MIXING, other.LIMITS, other.TEMPERATURES/other.LIMITS.name)
  measurements = {}
  for path in sources:
    with path.open(encoding='utf-8') as stream:
      for r in csv.DictReader(stream):
        key = r['input_sha256']
        if key in measurements or r['production_allowed'] != 'no':
          raise ValueError('Repeated or invalid recovery record')
        ####
        measurements[key] = r
      ####
    ####
  ####
  indexed: dict = {}
  for d in decisions:
    if d['experimental'] != 'conditional':
      continue
    ####
    key = d['mixed_input_sha256']
    record = measurements.pop(key, None)
    if (not record or record['case_id'] != d['mixed_id'] or float(record['full_path_m']) != d['mixed_whole_end_m']
        or any(float(record[k]) != d[k] for k in ('gamma', 'reservoir_K', 'crosswind_mps'))):
      raise ValueError('Missing or mismatched thermal endpoint at '+d['guide_id'])
    ####
    lengths = {k: float(record[k+'_m']) for k in RECOVERY}
    if not all(0. < x <= d['mixed_whole_end_m'] for x in lengths.values()) or max(lengths.values()) != d['mixed_whole_end_m']:
      raise ValueError('Inconsistent dilution, temperature or speed stop')
    ####
    result: dict = {k+'_limit_m': v for k, v in lengths.items()}
    result['last_limit'] = '+'.join(k for k, x in lengths.items() if x == d['mixed_whole_end_m'])
    indexed[key] = result
  ####
  if measurements:
    raise ValueError('Unmatched thermal endpoint')
  ####
  return indexed
####


def assemble(groups, results):
  """Retain all 125 controls and the full set of trial decisions, including refusals."""
  rows, regions, transfers, limits = [], [], [], []
  atlas = {}
  for job, batch in zip(groups, results, strict=True):
    source = job[2].case_id
    if source in atlas:
      raise ValueError('Repeated source '+source)
    ####
    atlas[source] = pack(job, batch, rows, regions, transfers)
    limits.extend(limit_rows(batch))
  ####
  plan = trials.protocol()
  if len(atlas) != plan['atlas']['launches'] or len(rows) != 10*len(atlas) or not transfers:
    raise ValueError('Incomplete comparison')
  ####
  counts = Counter(v['status'] for v in atlas.values())
  print(dict(counts), len(regions), 'gas inventories and', len(transfers), 'cell balances')
  content = dict(protocol_sha256=plan['digest'], launches=atlas)
  return {OUTPUT: json.dumps(content, separators=(',', ':'), allow_nan=False)+'\n', PRESSURE: csv_text(rows),
          REGIONS: csv_text(regions), TRANSFERS: csv_text(transfers), MIXING: csv_text(limits)}
####


def check_launch(study, source, scale, plan, guide_ids):
  """Check the solver inputs, decisions and retained reference field at one supply."""
  name = source.case_id
  cases = dict(trials.cases(source, plan['atlas'], scale))
  rows = {r['trial']: r for r in study['trials']}
  if (len(rows) != len(study['trials']) or list(rows) != list(cases) or study['scale'] != scale
      or study['status'] != admitted(rows, plan['atlas'])):
    raise ValueError('Incomplete or reordered mixed study at '+name)
  ####
  for label, r in rows.items():
    cfg = cases[label]
    if (r['source_id'] != name or r['input_sha256'] != canonical_digest(cfg) or r['rings'] != cfg.march.rings
        or r['production_allowed'] != 'no'
        or (r['stop'] == trials.DECAY) != (r['still_decay_m'] is not None and r['wind_decay_m'] is not None)):
      raise ValueError('Changed pressure trial at '+name)
    ####
  ####
  accepted = study['status'] == 'conditional'
  if (accepted and set(study['fields']) not in ({'0'}, {'0', '50'})) or (not accepted and study['fields']):
    raise ValueError('Unexpected pressure fields at '+name)
  ####
  for speed, suffix in gas.WINDS:
    field = study['fields'].get(str(int(speed)))
    if field is None:
      continue
    ####
    primary = 'radial-'+str(plan['atlas']['field_rings'])
    actual = trials.wind_case(cases[primary], speed)
    key = suffix+'_decay_m'
    if (field['input'] != actual.model_dump(mode='json') or field['input_digest_sha256'] != canonical_digest(actual)
        or field['guide_id'] != guide_ids[str(int(speed))] or field['case_id'] != actual.case_id
        or field['crosswind_mps'] != speed or field['shock_end_m'] != rows[primary][key]
        or field['complete_cells'] != rows[primary]['completed_cycles'] or field['route'] != 'train'
        or field['cell_error_bound'] > plan['controls']['flux_limit']):
      raise ValueError('Changed mixed section inputs at '+name)
    ####
  ####
####


def read_study():
  """Bind the compact fields to the registered physical input and ten trial identities."""
  data, plan = json.loads(OUTPUT.read_bytes()), trials.protocol()
  if data['protocol_sha256'] != plan['digest'] or len(data['launches']) != plan['atlas']['launches']:
    raise ValueError('Changed mixed pressure protocol or launch count')
  ####
  for _, _, source, scale, _ in launches(plan):
    name = source.case_id
    study = data['launches'][name]
    check_launch(study, source, scale, plan, {str(int(w)): name+'-'+suffix for w, suffix in gas.WINDS})
  ####
  return data
####


def all_studies():
  from scripts.coverage_mixed_supplies import supplemental

  yield from read_study()['launches'].items()
  yield from supplemental()
  yield from supplemental(thermal=True)
####


def guide_name(source, check, speed, suffix):
  return check.get('guide_ids', {}).get(str(int(speed)), source+'-'+suffix)
####


def matches_guide(source, check, speed, ref):
  """Some physical controls have an earlier source ID in the size guide."""
  if ref['crosswind_mps'] != speed:
    return False
  ####
  if 'guide_ids' not in check:
    return ref['source_id'] == source
  ####
  k = str(int(speed))
  return (ref['case_id'] == check['guide_ids'][k]
          and canonical_digest(gas._key(ref['input'])) == check['physical_inputs'][k])
####


def roadmap(groups, estimates, *, launches=None):
  """Count pressure alternatives inside their original groups, without changing the size denominator."""
  from scripts.coverage_resolution import LEVELS, METRICS

  if launches is None:
    launches = all_studies()
  ####
  refs = {r['case_id']: r for r in estimates}
  index = {g['id']: g for g in groups}
  for group in groups:
    group.update(mixed_attempts=0, mixed_outputs=0, mixed_from_bulk=0, mixed_withheld=0, mixed_cells=0)
  ####
  decisions = []
  keys = ('ambient_Pa', 'ambient_K', 'nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'gamma',
          'reservoir_Pa', 'reservoir_K', 'crosswind_mps', 'geopotential_altitude_km', 'exit_pressure_Pa')
  values = ('end_m', 'maximum_diameter_m', 'end_x_m', 'end_drift_m', 'volume_m3', 'volume_mean_temperature_K',
            'volume_mean_pressure_Pa', 'volume_mean_mach', 'max_mach', 'volume_mean_density_kgpm3', 'volume_mean_speed_mps')
  endpoints = ('complete_cells', 'decay_minimum_cells', 'decay_maximum_cells', 'shock_end_m',
               'decay_earliest_m', 'decay_latest_m', 'low_temperature_caution', 'uniform_atmosphere_caution')
  visited = set()
  for source, check in launches:
    for speed, suffix in gas.WINDS:
      name = guide_name(source, check, speed, suffix)
      if name in visited:
        raise ValueError('Repeated control '+name)
      ####
      visited.add(name)
      ref = refs[name]
      field = check['fields'].get(str(int(speed)))
      group = index[ref['group']]
      if (ref['route'] not in ('train', 'bulk') or ref['status'] != 'modeled'
          or not matches_guide(source, check, speed, ref) or canonical_digest(FullPlumeCase.model_validate_json(
              json.dumps(ref['input']), strict=True)) != ref['input_digest_sha256']
          or (field and gas._key(field['input']) != gas._key(ref['input']))):
        raise ValueError('Mismatched pressure comparison at '+name)
      ####
      group['mixed_attempts'] += 1
      status = check['status']
      if field:
        group['mixed_outputs'] += 1
        group['mixed_from_bulk'] += int(ref['route'] == 'bulk')
        group['mixed_cells'] += field['complete_cells']
      else:
        group['mixed_withheld'] += 1
        if status == 'conditional':
          status = 'overlap'
        ####
      ####
      design = f"{ref['nozzle']}-{ref['area_ratio']:g}-{ref['lip_angle_deg']:g}"
      setting = design+'/'+gas._condition(dict(ref, source_id=name.rsplit('-g', 1)[0]))
      target = 'cells/1?pressure=mixed' if field else 'trials'
      if 'guide_ids' in check:
        target += ('&' if field else '?')+f"gas={ref['gamma']:g}-{ref['reservoir_K']:g}"
      ####
      row = dict(group=ref['group'], setting=setting, guide_id=name, guide_input_sha256=ref['input_digest_sha256'],
                 shape=ref['shape'], **{k: ref[k] for k in keys}, standard=ref['route'], standard_stop=ref['train_status'],
                 experimental=status, mixed_id=field['case_id'] if field else None,
                 mixed_input_sha256=field['input_digest_sha256'] if field else None,
                 trials_decayed=sum(t['stop'] == trials.DECAY for t in check['trials']),
                 trials_subsonic=sum(bool(t['subsonic_stations']) for t in check['trials']),
                 trials_with_local_gain=sum(bool(t['caution']) for t in check['trials']),
                 mixed_pressure_rings=field['mixed_rings'] if field else None,
                 balance_bound=field['cell_error_bound'] if field else None,
                 comparison='pairs.html#'+setting+'/0.1/'+target, production_allowed='no')
      for label, item in (('standard_', ref), ('mixed_', field)):
        row.update({label+k: item[k] if item else None for k in endpoints})
        for level, prefix in ((0., 'whole_'), (.1, 'ten_')):
          vector = item['fields' if label == 'mixed_' else 'regions'][LEVELS.index(level)] if item else None
          row.update({label+prefix+k: vector[METRICS.index(k)] if vector else None for k in values})
        ####
      ####
      decisions.append(row)
    ####
  ####
  if any(g['mixed_attempts'] > g['size_attempts'] or g['mixed_from_bulk'] > g['size_bulk']
         or g['mixed_outputs']-g['mixed_from_bulk'] > g['size_train']
         or g['mixed_outputs']+g['mixed_withheld'] != g['mixed_attempts'] for g in groups):
    raise ValueError('A pressure alternative is missing its primary result')
  ####
  return decisions
####


def _family_flags(decisions):
  """Apply the same decision to all three supplies in both winds."""
  flags = {}
  expected = {(temp, speed) for temp in gas.TEMPERATURES for speed, _ in gas.WINDS}
  seen = set()
  for r in decisions:
    key = r['setting'], r['gamma']
    wind = r['crosswind_mps']
    if (wind not in (0., 50.) or r['shape'] != ('curved' if wind else 'straight')
        or r['guide_input_sha256'] in seen or r['production_allowed'] != 'no'):
      raise ValueError('Unexpected or repeated gas comparison')
    ####
    seen.add(r['guide_input_sha256'])
    pair = flags.setdefault(key, {})
    at = r['reservoir_K'], wind
    if at in pair:
      raise ValueError('Repeated temperature and wind')
    ####
    pair[at] = r
  ####
  result = {}
  fixed = ('nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'ambient_Pa', 'ambient_K',
           'geopotential_altitude_km', 'reservoir_Pa', 'exit_pressure_Pa')
  for key, group in flags.items():
    if set(group) != expected or len({tuple(r[k] for k in fixed) for r in group.values()}) != 1:
      raise ValueError(f'Unmatched temperature or wind at {key}')
    ####
    good = [r for r in group.values() if r['experimental'] == 'conditional']
    if any(type(r[k]) is not bool for r in good
           for k in ('mixed_low_temperature_caution', 'mixed_uniform_atmosphere_caution')):
      raise ValueError('Incomplete warnings for a temperature comparison')
    ####
    over = any(r['exit_pressure_Pa'] < r['ambient_Pa']*.9999 for r in group.values())
    cold = any(r['mixed_low_temperature_caution'] for r in good)
    far = any(r['mixed_uniform_atmosphere_caution'] for r in good)
    complete = len(good) == 6
    result[key] = dict(accepted_all_six=complete, overexpanded=over, any_cold=cold, any_long=far,
                       unflagged_all_six=complete and not (over or cold or far))
  ####
  return result
####


def temperature_comparison(decisions):
  """Match each physical source and wind before comparing the three temperature series."""
  decisions = list(decisions)
  families = {}
  fixed = ('setting', 'group', 'shape', 'nozzle', 'area_ratio', 'lip_angle_deg', 'exit_diameter_m', 'ambient_Pa',
           'ambient_K', 'geopotential_altitude_km', 'reservoir_Pa', 'gamma', 'crosswind_mps')
  for entry in decisions:
    key = tuple(entry[k] for k in fixed)
    series = families.setdefault(key, {})
    t = entry['reservoir_K']
    if t in series:
      raise ValueError('Repeated temperature at '+entry['guide_id'])
    ####
    series[t] = entry
  ####
  if any(set(series) != set(gas.TEMPERATURES) for series in families.values()):
    raise ValueError('Unmatched temperature in supply comparison')
  ####
  flags = _family_flags(decisions)
  limits = _mixing_limits(decisions)
  columns = ('guide_id', 'standard', 'experimental', 'mixed_complete_cells', 'mixed_shock_end_m',
             'mixed_whole_end_m', 'mixed_whole_maximum_diameter_m', 'mixed_ten_end_m',
             'mixed_ten_maximum_diameter_m', 'mixed_ten_end_x_m', 'mixed_ten_end_drift_m',
             'mixed_ten_volume_m3', 'mixed_ten_volume_mean_temperature_K', 'mixed_ten_volume_mean_pressure_Pa',
             'mixed_ten_volume_mean_mach', 'mixed_ten_volume_mean_density_kgpm3', 'mixed_ten_volume_mean_speed_mps',
             'mixed_decay_minimum_cells', 'mixed_decay_maximum_cells', 'mixed_decay_earliest_m', 'mixed_decay_latest_m',
             'mixed_low_temperature_caution', 'mixed_uniform_atmosphere_caution', 'mixed_input_sha256',
             'guide_input_sha256', 'comparison', 'trials_decayed')
  for key, series in families.items():
    supported = all(r['experimental'] == 'conditional' for r in series.values())
    row: dict = dict(zip(fixed, key, strict=True))
    row.update(accepted_at_all_temperatures=supported, production_allowed='no',
               exit_pressure_Pa=series[500.]['exit_pressure_Pa'], **flags[row['setting'], row['gamma']])
    for temp in gas.TEMPERATURES:
      tag = f't{temp:g}_'
      row.update({tag+k: series[temp][k] for k in columns})
      stops = limits.get(series[temp]['mixed_input_sha256'], {})
      for key_name in (*[q+'_limit_m' for q in RECOVERY], 'last_limit'):
        row[tag+key_name] = stops.get(key_name)
      ####
    ####
    for k in columns[4:9]:
      row[k+'_1500_over_500'] = series[1500.][k]/series[500.][k] if supported else None
    ####
    yield row
  ####
####


def render_supply(rows, *, linked=True):
  """One local page of six-way measurements, including omitted launches."""
  if not rows or len({(r['gamma'], r['setting'], r['shape']) for r in rows}) != len(rows):
    raise ValueError('Missing or repeated six-way measurements')
  ####
  template = Path(__file__).with_name('coverage_supply.html').read_text(encoding='utf-8')
  slot = '/* SUPPLY_MATRIX */'
  if template.count(slot) != 1:
    raise ValueError('Expected one supply data slot')
  ####
  data = dict(rows=rows, linked=linked, production_allowed='no')
  return template.replace(slot, json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c'))
####


def _temperature_summary(decisions):
  from statistics import median

  matched = list(temperature_comparison(decisions))
  rows = [
    '#### What changes when the reservoir gets hotter?',
    '',
    'The [supply guide](coverage/supply.html) and [temperature table](coverage/mixed_temperatures_v1.csv) match nozzle, atmosphere,',
    'gas and wind at 500, 800 and 1,500 K. The last columns give the median percentage change from',
    '500 to 1,500 K among settings with an experimental field at all three temperatures. Width is',
    'the maximum diameter normal to the curved or straight path. The gas columns use a 10% cutoff.',
    '',
    '| γ | Shape | Matched | All three | Same count | Pressure end | Gas path | Gas width |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for gamma in gas.GAMMAS:
    for shape, title in (('straight', 'Straight'), ('curved', 'Washed')):
      group = [r for r in matched if r['gamma'] == gamma and r['shape'] == shape]
      active = [r for r in group if r['accepted_at_all_temperatures']]
      same = sum(len({r[f't{t:g}_mixed_complete_cells'] for t in gas.TEMPERATURES}) == 1 for r in active)
      ratios = [median(r['mixed_'+k+'_1500_over_500'] for r in active) for k in
                ('shock_end_m', 'ten_end_m', 'ten_maximum_diameter_m')] if active else []
      cells = ' | '.join(f'{(ratio-1.)*100:+.1f}%' for ratio in ratios) if active else '— | — | —'
      rows.append(f'| {gamma:g} | {title} | {len(group)} | {len(active)} | {same} | {cells} |')
    ####
  ####
  return rows+[
    '',
    'Exit Mach and pressure ratio are unchanged in this perfect gas experiment. The inlet fluxes,',
    'wind response, physical pressure length and mixed gas properties are recalculated at each supply.',
    '',
  ]
####


def summary(decisions):
  """Give the overlap with primary results, the spread across trials, and the effects on sizing."""
  allowed = [r for r in decisions if r['experimental'] == 'conditional']
  if not allowed:
    raise ValueError('No conditional pressure field')
  ####
  lines = [
    '#### Where does the experimental pressure model give a train?',
    '',
    f"These {len(decisions)//2} launches in still air and 50 m/s crosswind are a subset of the size guide.",
    'The [comparison](coverage/mixed_comparison_v1.csv) keeps both calculations at the same operating point.',
    'The standard count above stays unchanged. The column *From bulk* counts experimental fields',
    'where the standard treatment gives only a bulk size. Each field uses 32 pressure rings.',
    'The cell and endpoint ranges include all ten experimental pressure trials.',
    '',
    '| Shape | Inputs | Fields | From bulk | Withheld | Cells per train | Pressure end, m |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for shape, name in (('straight', 'Straight'), ('curved', 'Washed')):
    rows = [r for r in decisions if r['shape'] == shape]
    ok = [r for r in allowed if r['shape'] == shape]
    gained = sum(r['standard'] == 'bulk' for r in ok)
    cells = f"{min(r['mixed_decay_minimum_cells'] for r in ok)}–{max(r['mixed_decay_maximum_cells'] for r in ok)}" if ok else '—'
    span = (f"{min(r['mixed_decay_earliest_m'] for r in ok):.3g}–"
            f"{max(r['mixed_decay_latest_m'] for r in ok):.3g}") if ok else '—'
    lines.append(f'| {name} | {len(rows)} | {len(ok)} | {gained} | {len(rows)-len(ok)} | {cells} | {span} |')
  ####
  cells = sum(r['mixed_complete_cells'] for r in allowed)
  bound = max(r['balance_bound'] for r in allowed)
  peak = {k: max(abs(r['mixed_ten_'+k]/r['standard_ten_'+k]-1.) for r in allowed)
          for k in ('end_m', 'maximum_diameter_m', 'max_mach', 'volume_mean_temperature_K')}
  lines.extend([
    '',
    'The [reference balances](coverage/mixed_handoffs_v1.csv), [other gases at 800 K](validation/supplements/mixed_supplies_v1/handoffs.csv)',
    f"and [other temperatures](validation/supplements/mixed_temperatures_v1/handoffs.csv) cover {cells:,} experimental cells and",
    f"{cells-len(allowed):,} internal transfers. The largest reported gas or balance error bound is {bound:.3g}.",
    f"At 10% exhaust, the largest changes relative to the standard field are {100*peak['end_m']:.3g}% in path,",
    f"{100*peak['maximum_diameter_m']:.3g}% in width, {100*peak['max_mach']:.3g}% in peak Mach and",
    f"{100*peak['volume_mean_temperature_K']:.3g}% in volume mean temperature.",
    'Both use the same air uptake and pressure loss assumptions. Agreement cannot validate the mixing length.',
    'See the [individual trials](coverage/mixed_trials_v1.csv), [gas regions](coverage/mixed_regions_v1.csv)',
    'and [measured pressures and widths](coverage/mixed.html). The additional gases have a',
    'separate [trial and region record](validation/supplements/mixed_supplies_v1/README.md).',
    '',
  ])
  return lines+_temperature_summary(decisions)
####


def build():
  workers = max(1, min(6, int(os.environ.get('PLUME_STUDY_WORKERS', '2'))))
  groups = list(launches(trials.protocol()))
  if workers == 1:
    return assemble(groups, map(evaluate, groups))
  ####
  with ProcessPoolExecutor(max_workers=workers) as pool:
    return assemble(groups, pool.map(evaluate, groups))
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, content in build().items():
    if args.check:
      if path.read_text(encoding='utf-8') != content:
        raise ValueError('Outdated mixed calculation '+path.name)
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
