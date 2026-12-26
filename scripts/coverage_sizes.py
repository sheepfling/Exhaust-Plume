"""A smaller size and gas-property guide to the full plume coverage study."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median
from textwrap import fill

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts.coverage_full import _round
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


def render_sizes(results):
  """Single HTML file including complete runnable inputs, without geometry buffers."""
  template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
  marker = '/* PLUME_SIZES */'
  if template.count(marker) != 1:
    raise ValueError('Size guide template requires one data marker')
  ####

  def encode(obj):
    return json.dumps(obj, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  ####

  data = '{"columns":'+encode(COLUMNS)+',"levels":'+encode(LEVELS)+',"cases":[\n'+',\n'.join(map(encode, results))+'\n]}'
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
  clean = {s['case_id']: s for s in selected if not s['low_temperature_caution'] and not s['uniform_atmosphere_caution']}
  pairs = [(clean[s['source_id']+'-still'], s) for s in clean.values()
           if s['crosswind_mps'] == 50. and s['source_id']+'-still' in clean]
  if not pairs:
    return []
  ####
  lines = [
    '#### Same nozzle and atmosphere at two wind speeds',
    '',
    f'Among {len(clean):,} settings without either model caution, {len(pairs):,} pairs have both still air and a '
    f'50 m/s crosswind. In {sum(a["route"] == "bulk" for a, _ in pairs)} pairs the near field is a bulk estimate. '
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


def size_summary(results):
  selected = [s for s in results if s['regions']]
  bulk = sum(s['route'] == 'bulk' for s in selected)
  lines = [
    '### How large are the modeled plumes?',
    '',
    '[Compare sizes and gas properties](coverage/sizes.html) · [Operating points by region](coverage/plume_sizes_v1.csv)',
    '',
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
    'The detailed viewer uses its original 32-ring mixing profile. The pressure trials are the same. '
    'The guide preserves all open windows and rejected turns outside the size ranges. '
    'These are sample ranges under chosen mixing limits. They carry no probability or qualification claim.',
    '',
  ])
  return [fill(line, width=96, break_on_hyphens=False, break_long_words=False)
          if len(line) > 190 and not line.startswith(('|', '[')) else line for line in lines+paired_summary(selected)]
####
