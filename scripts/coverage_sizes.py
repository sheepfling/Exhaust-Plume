"""A smaller size and gas-property guide to the full plume coverage study."""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
from statistics import median
from textwrap import fill

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, choking_back_pressure_Pa, discharge
from exhaust_plume.util.atmosphere.pdas_atmosphere_interpolator import calculateAtmosphereStateFromGeopotentialAltitude as atmosphere
from scripts.coverage_full import _round
from scripts.nozzle_attachment import notice
from scripts.coverage_resolution import LEVELS, METRICS, TRIALS, trial_case

SOURCE = (
  'case_id', 'source_id', 'suite', 'group', 'shape', 'nozzle', 'area_ratio', 'lip_angle_deg', 'throat_m2', 'exit_diameter_m',
  'gamma', 'reservoir_K', 'reservoir_Pa', 'reservoir_to_ambient_ratio', 'geopotential_altitude_km',
  'ambient_Pa', 'ambient_K', 'crosswind_mps', 'wind_coupled', 'design_mach', 'design_pressure_Pa',
  'design_temperature_K', 'design_speed_mps', 'design_density_kgpm3', 'design_mass_flow_kgps', 'discharge',
  'exit_mach', 'exit_mass_flow_kgps',
  'exit_pressure_Pa', 'exit_temperature_K', 'exit_speed_mps', 'exit_density_kgpm3', 'net_thrust_N', 'exit_energy_W',
  'route', 'train_status', 'extent_status', 'complete_cells', 'shock_end_m', 'decay_minimum_cells',
  'decay_maximum_cells', 'decay_earliest_m', 'decay_latest_m', 'ambient_knudsen', 'maximum_core_knudsen',
  'source_digest_sha256', 'production_allowed',
)
DIMS = ('path_over_D', 'width_over_D', 'aligned_min_width_m', 'aligned_max_width_m',
        'primary_width_m', 'primary_end_m', 'primary_volume_m3')
COLUMNS = (*METRICS, *DIMS)
ALIGNED = [i for i, (family, _, _) in enumerate(TRIALS) if family == 'aligned']


def _refinements(case, row):
  """Restrict comparisons to closed runs with a unique sweep on every aligned grid."""
  if row['route'] in ('free', 'rejected'):
    return 'window' if row['route'] == 'free' else 'rejected', []
  ####
  if row['extent_status'] != 'mixed-to-thresholds':
    raise ValueError('Expected a complete primary endpoint for '+case['case_id'])
  ####
  trials = case['resolution']
  if any(trials[i] is None for i in ALIGNED):
    return 'grid-dependent', []
  ####
  output = []
  for k in range(len(LEVELS)):
    vector = trials[ALIGNED[-1]][k]
    primary = trials[0][k]
    widths = [trials[i][k][1] for i in ALIGNED]
    d = row['exit_diameter_m']
    output.append([*vector, *_round([vector[0]/d, vector[1]/d]), min(widths), max(widths), primary[1], primary[0], primary[2]])
  ####
  return 'modeled', output
####


def sizes(inputs, records):
  """Each row retains the primary ID and the exact input for its chosen resolution."""
  results = []
  for row, case in zip(inputs, records, strict=True):
    name = row['case_id']
    if (case['case_id'] != name or case['source_digest_sha256'] != row['source_digest_sha256']
        or case['route'] != row['route']):
      raise ValueError('Size guide source mismatch at '+name)
    ####
    source = FullPlumeCase.model_validate_json(json.dumps(case['config']), strict=True)
    if canonical_digest(source) != row['source_digest_sha256']:
      raise ValueError('Stale input for '+name)
    ####
    status, vectors = _refinements(case, row)
    chosen = trial_case(source, *TRIALS[ALIGNED[-1]]) if vectors else source
    data = {k: row.get(k) for k in SOURCE}
    # Even a rejected turn has an independently computed exit state.
    for field in ('mach', 'mass_flow_kgps', 'pressure_Pa', 'temperature_K', 'speed_mps', 'density_kgpm3', 'energy_W'):
      if data['exit_'+field] != case['exit'][field]:
        raise ValueError(f'Inconsistent discharge {field} at {name}')
      ####
    ####
    window = status == 'window'
    # Compare the actual fine-grid dimensions with the local scale
    # height. Include any gas below the cold diagnostic threshold.
    if vectors:
      h = case.get('ambient_scale_height_m')
      large = bool(h and max(vectors[0][:2]) > .1*h)
      cold = vectors[0][METRICS.index('min_temperature_K')] < 100.
    else:
      large = row.get('uniform_atmosphere_caution')
      cold = row.get('low_temperature_caution')
    ####
    data.update(
      status=status, window_path_m=row.get('retained_length_m') if window else None,
      window_width_m=row.get('max_diameter_m') if window else None, uniform_atmosphere_caution=large,
      low_temperature_caution=cold, grid_family='aligned' if vectors else None,
      mixed_rings=chosen.profile.nodes if vectors and chosen.profile else None,
      tail_stations=chosen.tail_stations if vectors else None, input_digest_sha256=canonical_digest(chosen),
    )
    results.append(dict(data, regions=vectors, input=chosen.model_dump(mode='json')))
  ####
  if len({s['case_id'] for s in results}) != len(results):
    raise ValueError('Repeated operating point in size guide')
  ####
  return results
####


def size_rows(results):
  """Place the operating conditions beside every region, with missing sizes blank."""
  for item in results:
    common = {k: v for k, v in item.items() if k not in ('input', 'regions')}
    levels = zip(LEVELS, item['regions'], strict=True) if item['regions'] else [(None, [None]*len(COLUMNS))]
    for value, vector in levels:
      yield dict(common, at_least=value, **dict(zip(COLUMNS, vector, strict=True)))
    ####
  ####
####


@lru_cache(maxsize=4096)
def _crossing_km(pressure_Pa, per_K=False):
  """Invert the same 0–80 km table as the altitude sweep, including its temperature for Kn."""
  def difference(km):
    air = atmosphere(1000.*km)
    if not air.is_valid:
      raise ValueError('Height outside the atmosphere table')
    ####
    return air.pressure_Pa-pressure_Pa*(air.temperature_K if per_K else 1.)
  ####
  lo, hi = 0., 80.
  if difference(lo) < 0 or difference(hi) > 0:
    return None
  ####
  if not difference(lo):
    return lo
  ####
  for _ in range(44):
    mid = (lo+hi)/2
    if difference(mid) > 0:
      lo = mid
    else:
      hi = mid
    ####
  ####
  # At a layer break the table itself can be slightly discontinuous.
  # A height is a crossing only if the corresponding pressure agrees.
  at = atmosphere(hi*1000)
  if abs(difference(hi)) > 1.e-7*at.pressure_Pa:
    return None
  ####
  return _round(hi)
####


def pressure_landmarks(row):
  """Supply pressure, exit model and ambient continuum screen for this exact guide input."""
  case = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  source = discharge(case)
  if source.branch != row['discharge'] or _round(source.design.static_pressure_Pa) != row['design_pressure_Pa']:
    raise ValueError('Discharge landmarks disagree with '+row['case_id'])
  ####
  # The hard-sphere screen is proportional to temperature at fixed
  # diameter. An altitude crossing uses local T, even for a fixed-T run.
  per_K = case.knudsen(1., 1., source.diameter_m)/case.knudsen_limit
  choke = choking_back_pressure_Pa(case)
  shock = source.normal_shock_pressure_Pa
  return {
    'attachment': notice(case, source),
    'choking_Pa': _round(choke), 'choking_km': _crossing_km(choke),
    'exit_shock_Pa': _round(shock), 'exit_shock_km': _crossing_km(shock) if shock else None,
    'design_km': _crossing_km(source.design.static_pressure_Pa),
    'ambient_floor_Pa': _round(per_K*case.ambient_temperature_K), 'ambient_floor_km': _crossing_km(per_K, True),
  }
####


def render_sizes(results, adjustment=None, limits=None, shear=None, review=None, stops=None):
  """Single HTML file including complete runnable inputs, without geometry buffers."""
  template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
  marker = '/* PLUME_SIZES */'
  if template.count(marker) != 1:
    raise ValueError('Size guide template requires one data marker')
  ####

  def encode(obj):
    return json.dumps(obj, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  ####

  data = ('{"columns":'+encode(COLUMNS)+',"levels":'+encode(LEVELS)+',"adjustment":'+encode(adjustment)
          +',"limitsStudy":'+encode(limits)+',"shearStudy":'+encode(shear)
          +',"review":'+encode(review)+',"decayStudy":'+encode(stops)
          +',"landmarks":'+encode({r['case_id']: pressure_landmarks(r) for r in results})
          +',"cases":[\n'+',\n'.join(map(encode, results))+'\n]}')
  return template.replace(marker, data)
####


def record_coverage(groups, results):
  """Map all distinct plume settings back to the same planning groups as the main study."""
  conditions = ('nozzle', 'throat_m2', 'area_ratio', 'lip_angle_deg', 'gamma', 'reservoir_K', 'reservoir_Pa',
                'ambient_Pa', 'ambient_K', 'crosswind_mps')
  if (len({r['case_id'] for r in results}) != len(results)
      or len({tuple(r[k] for k in conditions) for r in results}) != len(results)):
    raise ValueError('Duplicate setting in the consolidated plume guide')
  ####
  by_group = defaultdict(list)
  for entry in results:
    by_group[entry['group']].append(entry)
  ####
  for g in groups:
    samples = by_group.pop(g['id'], [])
    states = Counter(e['status'] for e in samples)
    g.update(size_attempts=len(samples), size_endpoints=states['modeled'],
             size_gas_study=sum(bool(e.get('gas_case_id')) for e in samples),
             size_bulk=sum(e['route'] == 'bulk' and e['status'] == 'modeled' for e in samples),
             size_train=sum(e['route'] == 'train' and e['status'] == 'modeled' for e in samples),
             size_windows=states['window'], size_withheld=states['rejected']+states['grid-dependent'])
    if g['size_endpoints']+g['size_windows']+g['size_withheld'] != len(samples):
      raise ValueError('Unexpected size result for '+g['id'])
    ####
  ####
  if by_group:
    raise ValueError('Unmapped supplementary settings '+repr(list(by_group)))
  ####
####


def paired_summary(selected):
  """Compare matched operating conditions with and without the 50 m/s wind."""
  clean = [s for s in selected if not s['low_temperature_caution'] and not s['uniform_atmosphere_caution']]
  still_air = {s['source_id']: s for s in clean if not s['crosswind_mps']}
  pairs = [(still_air[s['source_id']], s) for s in clean
           if s['crosswind_mps'] == 50. and s['source_id'] in still_air]
  if not pairs:
    return []
  ####
  lines = [
    '#### Same nozzle and atmosphere at two wind speeds',
    '',
    f'Among {len(clean):,} settings without either model caution, {len(pairs):,} pairs have both still air and a '
    f'50 m/s crosswind. In {sum(a["route"] == "bulk" for a, _ in pairs):,} pairs the near field is a bulk estimate. '
    'Each percentage compares wind with still air for the same source, then takes the median over sources. '
    'The temperature columns give medians of volume-weighted means.',
    '',
    '| Local exhaust | Path in wind / still | Width in wind / still | Volume in wind / still | Still (K) | Wind (K) |',
    '| --- | ---: | ---: | ---: | ---: | ---: |',
  ]
  for k, level in enumerate(LEVELS):
    region = f'≥ {level:.0%}' if level else 'Whole plume'
    samples = [(a['regions'][k], b['regions'][k]) for a, b in pairs]
    ratios = [median(b[i]/a[i] for a, b in samples) for i in range(3)]
    j = METRICS.index('volume_mean_temperature_K')
    still, wind = median(a[j] for a, _ in samples), median(b[j] for _, b in samples)
    lines.append(f'| {region} | {ratios[0]:.1%} | {ratios[1]:.1%} | {ratios[2]:.1%} | {still:.1f} | {wind:.1f} |')
  ####
  return [*lines, '', 'The filters exclude runs with gas below 100 K or a length or width greater than 10% of the '
          'local scale height. The pairs use the same entrainment assumptions. Varying the crosswind coefficient '
          'alone can change the size substantially.', '']
####


def design_summary(results):
  """One fixed atmosphere across nozzles and one fixed nozzle across altitudes."""
  fixed = [r for r in results if r.get('gas_case_id') and r['gamma'] == 1.4 and r['reservoir_K'] == 800
           and r['reservoir_Pa'] == 2026500 and r['throat_m2'] == .01]
  if not fixed:
    return []
  ####
  designs = [r for r in fixed if r['ambient_Pa'] == 101325. and r['ambient_K'] == 300.]
  heights = [r for r in fixed if r['geopotential_altitude_km'] is not None and r['nozzle'] == 'round'
             and r['area_ratio'] == 9.]
  families = {'round': 'Parallel', 'bell': 'Bell', 'wide': 'Wide bell', 'cone': 'Cone'}
  lines = [
    '#### What changes with nozzle geometry or altitude?',
    '',
    'Each pair shows **still air / 50 m/s wind**. The reservoir is at 2.0265 MPa and 800 K, '
    'γ is 1.4 and the throat is 0.01 m². Whole is the path to all three mixing limits. The '
    'other columns describe gas containing at least 10% exhaust by mass. Width is the greatest '
    'diameter normal to the path. Temperature is a volume mean. Select either 10% size for the '
    'gas ranges and geometry. The cell column spans all ten trials when supported.',
    '',
    '**Hold air at 101,325 Pa and 300 K.** Each row changes the exit geometry. At 64∶1 the '
    'internal shock model gives a subsonic exit. It makes these contours equivalent at discharge.',
    '',
  ]

  def label(r):
    if r['area_ratio'] == 1.:
      return 'Converging'
    ####
    angle = f" {r['lip_angle_deg']:g}°" if r['nozzle'] == 'cone' else ''
    return f"{families[r['nozzle']]}{angle} · {r['area_ratio']:.5g}∶1"
  ####

  def cells(r):
    if r['route'] == 'train':
      a, b = r['decay_minimum_cells'], r['decay_maximum_cells']
      return f'{a}–{b}' if a != b else str(a)
    ####
    return {'matched': '0', 'subsonic': '0', 'bulk': 'Bulk', 'free': 'Open', 'rejected': 'Turn'}[r['route']]
  ####

  def magnitude(v):
    return f'{v:,.0f}' if abs(v) >= 1000 else f'{v:.4g}'
  ####

  def pair_table(rows, n, altitude):
    table = defaultdict(dict)
    for r in rows:
      key = r['geopotential_altitude_km'] if altitude else (r['area_ratio'], list(families).index(r['nozzle']), r['lip_angle_deg'])
      if r['crosswind_mps'] in table[key]:
        raise ValueError('Duplicate wind in the nozzle comparison')
      ####
      table[key][r['crosswind_mps']] = r
    ####
    if len(table) != n or any(set(pair) != {0., 50.} for pair in table.values()):
      raise ValueError('Incomplete nozzle or altitude comparison')
    ####
    headers = 'Altitude | Air (Pa)' if altitude else 'Nozzle | Exit Ø (m)'
    lines.extend([
      f'| {headers} | Whole (m) | 10% path × width (m) | 10% T (K) | 10% peak Mach | Cells |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
    ])
    for key in sorted(table):
      first, second = table[key][0.], table[key][50.]
      if first['source_id'] != second['source_id'] or cells(first) != cells(second):
        raise ValueError('Wind changed the nozzle or the pressure launch')
      ####
      pair = [first, second]
      names = ([f'{key:g} km', magnitude(first['ambient_Pa'])] if altitude else
               [label(first), f"{first['exit_diameter_m']:.4g}"])
      whole, sizes, temp, mach = [], [], [], []
      for entry in pair:
        data = entry['regions']
        if not data:
          whole.append('—')
          sizes.append(f"[{cells(entry)}](coverage/sizes.html#{entry['case_id']})")
          temp.append('—')
          mach.append('—')
          continue
        ####
        v = dict(zip(COLUMNS, data[LEVELS.index(.1)], strict=True))
        whole.append(magnitude(data[0][0]))
        size = f"{magnitude(v['end_m'])} × {magnitude(v['maximum_diameter_m'])}"
        sizes.append(f"[{size}](coverage/sizes.html#{entry['case_id']}?min=10)")
        temp.append(f"{v['volume_mean_temperature_K']:.1f}")
        mach.append(f"{v['max_mach']:.3g}")
      ####
      warning = ' cold' if any(r['regions'] and r['low_temperature_caution'] for r in pair) else ''
      warning += ' scale' if any(r['regions'] and r['uniform_atmosphere_caution'] for r in pair) else ''
      names[0] += warning
      values = [' / '.join(v) for v in (whole, sizes, temp, mach)]
      lines.append('| '+' | '.join([*names, *values, cells(first)])+' |')
    ####
  ####

  pair_table(designs, 21, False)
  lines.extend([
    '',
    '**Hold the parallel 9∶1 nozzle fixed.** The local standard atmosphere sets both air temperature '
    'and pressure at each geopotential altitude. Each row is a separate uniform-air calculation.',
    '',
  ])
  pair_table(heights, 12, True)
  return [*lines, '', 'Bulk means unresolved pressure waves. Zero means no external train. '
          'Open shows only initial expansion. Cold flags gas below 100 K. Scale flags a size greater '
          'than 10% of the local atmospheric scale height. Either flag calls for caution with both '
          'the dimensions and the gas properties.', '']
####


def gas_summary(results):
  """Within-condition changes on a common set of usable gas calculations."""
  selected = [s for s in results if s.get('gas_case_id')]
  if not selected:
    return []
  ####
  solved = Counter(s['route'] for s in selected)
  lines = [
    '#### Separate the effects of temperature and heat capacity',
    '',
    '[Compare nozzles, atmospheres and gases](coverage/gas.html) · [Seven-trial runs](coverage/gas_cases_v1.csv) · '
    '[Original regions](coverage/gas_regions_v1.csv) · [Original trials](coverage/gas_pressure_v1.csv)',
    '',
    f'The controlled comparison has {len(selected):,} settings. It adds '
    f'{sum(r["suite"] == "gas" for r in selected):,} to the guide and repeats '
    f'{sum(r["suite"] != "gas" for r in selected):,} existing controls. '
    'At each nozzle and atmosphere it varies the ratio of specific heats and reservoir temperature independently. '
    'Throat area is 0.01 m², reservoir pressure is 2.0265 MPa and molar mass is 28.9647 g/mol. '
    'The three nozzle-relative back pressures use the ideal exit at γ = 1.4 for all nine combinations.',
    '',
    f'Of these settings, {solved["train"]:,} show repeated cells, '
    f'{solved["matched"]+solved["subsonic"]:,} require no external train and {solved["bulk"]:,} '
    f'use a bulk adjustment. There are {solved["free"]:,} launch windows and {solved["rejected"]:,} '
    'turns without a single-valued field.',
    '',
    'For a like-for-like comparison, keep a nozzle and atmosphere only when all nine gas settings reach '
    'a mixing endpoint in both winds and pass both temperature and scale screens. Each entry is '
    'a median over this same set of pairs. Sizes and volume means refer to the region '
    'with at least 10% local exhaust. The train column counts individual runs, including both winds.',
    '',
    '| γ | Reservoir (K) | Pairs | Path still / wind (m) | Width still / wind (m) | Mean T still / wind (K) | Trains |',
    '| ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  panels = defaultdict(dict)
  for entry in selected:
    if not entry['regions'] or entry['low_temperature_caution'] or entry['uniform_atmosphere_caution']:
      continue
    ####
    key = tuple(entry[k] for k in ('nozzle', 'area_ratio', 'lip_angle_deg', 'ambient_Pa', 'ambient_K', 'crosswind_mps'))
    panels[key][entry['gamma'], entry['reservoir_K']] = entry
  ####
  settings = sorted({(s['gamma'], s['reservoir_K']) for s in selected})
  complete = {key for key, panel in panels.items() if len(panel) == 9}
  anchors = sorted(key[:-1] for key in complete if key[-1] == 0. and (*key[:-1], 50.) in complete)
  groups = [[panels[(*key, wind)] for key in anchors] for wind in (0., 50.)]
  if len(settings) != 9 or not anchors:
    raise ValueError('Need all nine gas settings in comparable still and wind runs')
  ####
  counts = str(len(anchors))
  for option in settings:
    gamma, temp = option
    row = [f'{gamma:g}', f'{temp:,.0f}', counts]
    for quantity in ('end_m', 'maximum_diameter_m', 'volume_mean_temperature_K'):
      at = LEVELS.index(.1)
      i = METRICS.index(quantity)
      row.append(' / '.join(f"{median(panel[option]['regions'][at][i] for panel in g):,.4g}" for g in groups))
    ####
    trains = sum(panel[option]['route'] == 'train' for g in groups for panel in g)
    lines.append('| '+' | '.join([*row, str(trains)])+' |')
  ####
  return [*lines, '', 'A change in γ can change the discharge branch or the pressure regime. These are '
          'constant-property gas comparisons with the same ambient gas. They do not simulate reacting exhaust.', '']
####


def survey_overview(results, bands):
  """Count settings once and put the same resolved gas and geometry as the guide first."""
  from scripts.coverage_matrix import ambient_band

  def line(label, items):
    closed = [r for r in items if r['status'] == 'modeled']
    routes = Counter(r['route'] for r in closed)
    starts = sum(r['status'] == 'window' for r in items)
    rejected = sum(r['status'] in ('rejected', 'grid-dependent') for r in items)
    zero = routes['matched']+routes['subsonic']
    if (len(closed) != routes['train']+routes['bulk']+zero or len(closed)+starts+rejected != len(items)
        or any(bool(r['regions']) != (r['status'] == 'modeled') for r in items)):
      raise ValueError('Unclassified plume result at '+label)
    ####
    counts = (len(items), len(closed), routes['train'], zero, routes['bulk'], starts, rejected)
    return '| '+label+' | '+' | '.join(f'{n:,}' for n in counts)+' |'
  ####

  covered = [r for r in results if r['status'] == 'modeled']
  reasons = Counter(r['train_status'] for r in covered if r['route'] == 'bulk')
  total = len(results)
  lines = [
    '### First goal · Full plume size and gas properties',
    '',
    f'**{len(covered):,} of {total:,} distinct settings reach the chosen end of mixing.** '
    'The three columns after Endpoints show how the model treats their pressure waves.',
    'Resolved trains reach decay on all ten pressure trials. Zero means an external train is',
    'unnecessary at a matched or subsonic exit. Bulk retains a size estimate with no cell count.',
    'The last two columns have no full size. Windows show only initial expansion. Withheld',
    'turns fail the unique-section check. Wind rows include the auxiliary weak-jet sweeps.',
    '',
    '| Atmosphere | Inputs | Endpoints | Trains | Zero | Bulk | Windows | Withheld |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  for moving, label in ((False, 'Still'), (True, 'Wind')):
    group = [r for r in results if bool(r['crosswind_mps']) == moving]
    selected = defaultdict(list)
    for item in group:
      selected[ambient_band(item['input']['ambient_pressure_Pa'])].append(item)
    ####
    if set(selected).difference(bands):
      raise ValueError('Missing atmosphere in the coverage plan')
    ####
    for key, display in bands.items():
      if selected[key]:
        lines.append(line(label+' · '+display, selected[key]))
      ####
    ####
    lines.append(line('**'+label+'**', group))
  ####
  lines.extend([
    line('**All**', results),
    '',
    f'Bulk estimates include {reasons["axial-sonic-limit"]:,} settings at the axial sonic guard, '
    f'{reasons["grid-disagreement"]:,} with competing pressure results and {reasons["sonic-exit"]:,} '
    'with an unresolved choked start. No transverse flow is prescribed in vacuum. A wind input in '
    'rarefied gas does not yield a curved mixing calculation.',
    '',
    '#### Example on the size guide grid',
    '',
    'The 9∶1 parallel nozzle has a 0.01 m² throat and a reservoir at 2.0265 MPa and 800 K.',
    'Here γ = 1.4 and the ambient gas is at 14.45 kPa and 300 K. Path and width follow',
    'the occupied gas on 128 rings aligned with the concentration boundaries. Gas values are',
    'volume means. The rows are nested regions and their masses must not be added together.',
    '',
    '| Air | Local exhaust | Path (m) | Width (m) | Volume (m³) | Exhaust (kg) | T (K) | p (kPa) | Mach | Speed (m/s) |',
    '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ])
  example = [r for r in covered if r['source_id'] == 'T2-A2-G2-under']
  if sorted(r['crosswind_mps'] for r in example) != [0., 50.]:
    raise ValueError('Missing 9∶1 reference pair')
  ####
  for row in sorted(example, key=lambda r: r['crosswind_mps']):
    label = '50 m/s' if row['crosswind_mps'] else 'Still'
    for level, vector in zip(LEVELS, row['regions'], strict=True):
      f = f'≥ {level:.0%}' if level else 'Whole'
      v = dict(zip(COLUMNS, vector, strict=True))
      query = f'?min={round(100*level)}' if level else ''
      lines.append(f'| [{label}](coverage/sizes.html#{row["case_id"]}{query}) | {f} | {v["end_m"]:,.2f} | '
                   f'{v["maximum_diameter_m"]:,.3f} | {v["volume_m3"]:,.2f} | {v["exhaust_mass_kg"]:,.4g} | '
                   f'{v["volume_mean_temperature_K"]:.1f} | {v["volume_mean_pressure_Pa"]/1000.:.4g} | '
                   f'{v["volume_mean_mach"]:.4g} | {v["volume_mean_speed_mps"]:.4g} |')
    ####
  ####
  lines.extend(['', 'The first study below retains its original 32-ring regions for comparison. '
                'Use the [size guide](coverage/sizes.html) for the aligned regions and [regional data](coverage/plume_estimates_v1.csv) '
                'for the full ranges, drift and axial reach.', ''])
  return [fill(value, 96, break_on_hyphens=False, break_long_words=False)
          if len(value) > 160 and not value.startswith('|') else value for value in lines]
####


def size_summary(results):
  selected = [s for s in results if s['regions']]
  bulk = sum(s['route'] == 'bulk' for s in selected)
  trains = [s for s in selected if s['route'] == 'train']
  note = []
  if trains:
    cycles = [s['complete_cells'] for s in trains]
    varying = sum(s['decay_minimum_cells'] != s['decay_maximum_cells'] for s in trains)
    note = [
      f'Across {len(results):,} distinct settings there are {len(trains):,} repeated trains. '
      f'On the 64-ring grid they contain {sum(cycles):,} complete pressure cycles, '
      f'from {min(cycles)} to {max(cycles)} per train. Counts change across the ten trials for '
      f'{varying:,} trains. All ten reach the pressure threshold in every train listed here.',
      '',
    ]
  ####
  lines = [
    '### How large are the modeled plumes?',
    '',
    '[Compare sizes and gas properties](coverage/sizes.html) · [Operating points by region](coverage/plume_estimates_v1.csv)',
    '',
    *note,
    f'The table covers {len(selected):,} endpoints, including {bulk:,} bulk estimates with unresolved shocks. '
    'Each entry gives the minimum, median and maximum over the sampled conditions, in metres. '
    'The still and wind populations have different operating points. Use paired rows in the size guide to isolate wind.',
    '',
    '| Wind | Region | Runs | Path to last section (m) | Maximum width (m) |',
    '| --- | --- | ---: | ---: | ---: |',
  ]

  def span(values):
    return ' / '.join(f'{v:,.0f}' if v >= 10000 else f'{v:,.4g}' for v in (min(values), median(values), max(values)))
  ####

  for label, moving in (('Still', False), ('Crosswind', True)):
    group = [s for s in selected if bool(s['crosswind_mps']) == moving]
    if not group:
      continue
    ####
    for k, f in enumerate(LEVELS):
      region = f'≥ {f:.0%} exhaust' if f else 'Whole plume'
      path = span([s['regions'][k][0] for s in group])
      width = span([s['regions'][k][1] for s in group])
      lines.append(f'| {label} | {region} | {len(group):,} | {path} | {width} |')
    ####
  ####
  lines.extend([
    '',
    'The guide uses 128 mixed rings with boundaries at all four exhaust fractions and 1,281 requested tail stations. '
    'The gas study shows these aligned measurements. The original geometry viewer retains its 32-ring mixing profile. '
    'The original study uses seven pressure trials. The guide also requires three finer trials for trains. '
    'The guide preserves all open windows and rejected turns outside the size ranges. '
    'These are sample ranges under chosen mixing limits. They carry no probability or qualification claim.',
    '',
  ])
  return [fill(line, width=96, break_on_hyphens=False, break_long_words=False)
          if len(line) > 190 and not line.startswith(('|', '[')) else line for line in lines+design_summary(results)+paired_summary(selected)+gas_summary(results)]
####
