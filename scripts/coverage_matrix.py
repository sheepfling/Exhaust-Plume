"""Rebuild the roadmap, operating matrix and measured point inventory."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import io
from itertools import product
import json
from math import isfinite
from pathlib import Path
import subprocess
import sys
from textwrap import wrap

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
COVERAGE = DOCS / 'coverage'
MASTER = DOCS / 'product_suite_master_plan_v1.md'
START = '<!-- coverage:start -->'
END = '<!-- coverage:end -->'
AXES = ('shape', 'nozzle', 'ambient', 'expansion', 'gas', 'time')
PRODUCTS = ('visual', 'signature', 'fpa')


def ambient_band(pressure):
  if not isfinite(pressure) or pressure < 0:
    raise ValueError('Ambient pressure must be finite and nonnegative')
  ####
  if pressure == 0:
    return 'zero'
  ####
  for limit, key in ((100000, 'sea'), (1000, 'lower'), (10, 'upper'), (0.1, 'thin')):
    if pressure >= limit:
      return key
    ####
  ####
  return 'near'
####


def expansion_band(regime, ratio):
  # Keep the solver's matched tolerance. Split large mismatches for planning only.
  if not isfinite(ratio) or ratio <= 0:
    raise ValueError('Invalid exit-to-ambient pressure ratio')
  ####
  if regime == 'matched':
    return 'matched'
  ####
  if regime == 'overexpanded':
    return 'overHigh' if ratio < 0.5 else 'over'
  ####
  if regime == 'underexpanded':
    return 'underHigh' if ratio >= 5 else 'under'
  ####
  raise ValueError(f'Unknown pressure regime {regime!r}')
####


def group_key(probe):
  band = ambient_band(float(probe['ambient_pressure_Pa']))
  expansion = 'free' if band == 'zero' else expansion_band(probe['regime'], float(probe['exit_to_ambient_pressure_ratio']))
  return (
    probe['shape'], probe['nozzle'], band, expansion,
    probe['gas'], probe['time'],
  )
####


def source_gap(shape, nozzle, ambient, expansion, gas, time):
  """First unresolved dependency, not a declaration of physical feasibility."""

  if ambient == 'zero':
    return 'Driver review' if shape == 'curved' else 'Vacuum model', 'WP3-V'
  ####
  if nozzle in ('slot', 'cluster', 'spike'):
    return 'Scope review', 'WP3-N'
  ####
  if ambient in ('near', 'thin'):
    return 'Continuum check', 'WP3-V'
  ####
  if nozzle != 'round':
    return 'Exit profile', 'WP3-N'
  ####
  if gas != 'perfect':
    return 'Chemistry', 'WP3-G'
  ####
  if expansion in ('overHigh', 'underHigh') or ambient == 'upper':
    return 'Pressure limit', 'WP3-P'
  ####
  if shape == 'curved':
    return 'Curved handoff', 'WP3-W'
  ####
  if time != 'steady':
    return 'Mission binding', 'WP4-M'
  ####
  if expansion == 'matched':
    return 'Matched extent', 'WP3-P'
  ####
  if expansion == 'over':
    return 'Overexpansion', 'WP3-P'
  ####
  return 'Nonuniform first cell', 'WP3-A'
####


def local_state(n, count, label):
  if not n:
    return 'Unrun'
  ####
  if not count:
    return 'Blocked'
  ####
  return label if count == n else 'Mixed'
####


def matrix(plan, probes):
  groups = defaultdict(list)
  for point in probes:
    groups[group_key(point)].append(point)
  ####
  for key in product(*(plan['axes'][k] for k in AXES)):
    shape, nozzle, ambient, expansion, gas, time = key
    if (ambient == 'zero') != (expansion == 'free'):
      continue
    ####
    gap, next_gate = source_gap(*key)
    members = groups.pop(key, [])
    visual = sum(p['visual'] == 'marginal' for p in members)
    region_maps = sum(p['regions'] == 'mapped' for p in members)
    overlapping = sum(p['overlapping_pairs'] > 0 for p in members)
    signature = sum(p['signature'] == 'synthetic' for p in members)
    failures = sum(p['solver_status'] == 'numerical_failure' for p in members)
    n = len(members)
    yield {
      'id': '.'.join(key), **dict(zip(AXES, key, strict=True)), 'scope': plan['nozzles'][nozzle][0],
      'source_gap': gap, 'next_gate': next_gate, 'points': n, 'failures': failures,
      'regions': 'No zones' if n and all(p['regions'] == 'no zones' for p in members)
      else local_state(n, region_maps, 'Mapped'),
      'regions_outputs': region_maps, 'maps_with_overlap': overlapping,
      'region_gate': plan['products']['visual']['gate'],
      'visual': local_state(n, visual, 'Marginal'), 'visual_outputs': visual,
      'signature': local_state(n, signature, 'Synthetic'), 'signature_outputs': signature,
      'fpa': 'No rays' if n else 'Unrun', 'fpa_outputs': 0,
      'external_visual': 'Open', 'external_signature': 'Open', 'external_fpa': 'Open',
    }
  ####
  if groups:
    raise ValueError(f'Unmapped probe groups: {list(groups)}')
  ####
####


def csv_text(rows):
  stream = io.StringIO()
  writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
  writer.writeheader()
  writer.writerows(rows)
  return stream.getvalue()
####


def component_checks():
  """Summarize fresh synthetic fixtures separately from nozzle-bound probes."""
  result = subprocess.run(
    [sys.executable, '-m', 'scripts.validate_product_lanes'], cwd=ROOT,
    stdout=subprocess.PIPE, text=True, check=True,
  )
  report = json.loads(result.stdout)
  if report['external_status'] != 'comparison-pending' or report['release_ready'] is not False:
    raise ValueError('Reconcile independent product decisions before refreshing the roadmap')
  ####
  lanes = report['lanes']
  visual = lanes['visual']['standardized_model_lanes']
  gray = lanes['curved_optical']['spatial_refinement']
  fpa = lanes['focal_plane_array']
  mission = lanes['mission_time']
  if not all((report['local_status'] == 'passed', visual['claim_separation_passed'],
              lanes['signature']['contract_interpolation_passed'], lanes['optical']['analytic_slab_and_chord_passed'],
              lanes['cross_product']['orthographic_area_integration_passed'], gray['passed'],
              fpa['camera_optics_contract_passed'], fpa['pixel_detector_contract_passed'],
              fpa['noise_sampling_contract_passed'], fpa['digitization_contract_passed'],
              mission['focal_plane_array']['selected_pixel_valid'])):
    raise ValueError('Local component evidence changed. Inspect scripts.validate_product_lanes.')
  ####
  times = ', '.join(f'{t:g}' for t in mission['visualization']['snapshot_times_s'])
  return [
    ('Visualization', visual['status'], f"{visual['bundle_count']} standardized model views including washed integral and planar research results. Each keeps its own claim limits."),
    ('Signature', lanes['signature']['status'], 'Table interpolation with explicit source data. Gas-derived emission remains open.'),
    ('Straight optics', lanes['optical']['status'], 'Analytic gray slab and chord checks with prescribed optical coefficients.'),
    ('Curved optics', lanes['curved_optical']['status'], f"At {gray['section_counts'][-1]} sections the circular path length error is {gray['absolute_error_m'][-1]:.3g} m against a {gray['error_tolerance_m']:.3g} m tolerance. This checks geometry only."),
    ('Ray to intensity', lanes['cross_product']['status'], 'Synthetic integration over projected area. This conversion is one-way.'),
    ('Detector', fpa['status'], 'Camera, pixel, sampled noise and digitization checks with synthetic inputs. No calibrated detector comparison.'),
    ('Mission', mission['status'], f'Synthetic visual snapshots at {times} s. A selected detector pixel passed the timeline check. Flight validation remains open.'),
  ]
####


def summary(plan, probes, rows, checks, flow):
  measured = sum(r['points'] > 0 for r in rows)
  mapped = [p for p in probes if p['regions'] == 'mapped']
  overlaps = sum(p['overlapping_pairs'] > 0 for p in mapped)
  empty = sum(p['regions'] == 'no zones' for p in probes)
  blocked = sum(p['regions'] == 'blocked' for p in probes)
  lines = [
    START,
    '',
    f"Screening baseline `{plan['baseline'][:8]}` · {plan['date']}",
    '',
    f"**{len(rows):,} planning groups · {measured} sampled groups · {len(probes)} operating points · 0 products externally accepted.**",
    '',
    'The sweep covers steady, straight, equivalent circular nozzles with constant gamma. Curved, mission and detector fixtures are separate component checks.',
    '',
    '| Product | Straight | Curved / washed | Product work |',
    '| --- | --- | --- | --- |',
  ]
  for item in plan['products'].values():
    lines.append(f"| {item['label']} | {item['straight'][0]} | {item['curved'][0]} | {item['gate']} |")
  ####
  lines += [
    '',
    '### First product milestone · Spatial regions',
    '',
    f"**{len(mapped)} maps · {sum(p['zone_count'] for p in mapped)} retained polygons · "
    f"{empty} matched points without zones · {blocked} blocked points.**",
    '',
    '[Explore the region maps](coverage/regions.html) or [download the polygon table](coverage/regions_v1.csv).',
    '',
    f"The spatial capability returned maps for {sum(p['regime'] == 'overexpanded' for p in mapped)} overexpanded "
    f"and {sum(p['regime'] == 'underexpanded' for p in mapped)} underexpanded cases. "
    'All maps are exploratory and stop at one cell.',
    '',
    f"**{overlaps} maps contain overlapping interiors.** {len(mapped) - overlaps} have no detected overlap. "
    'The viewer marks intersections and preserves gaps. A map alone cannot assign a unique state everywhere.',
    '',
    '### First-cell and conservation checks',
    '',
    f"**{sum(row['local_check'] == 'pass' for row in flow)} of {len(flow)} local checks pass.** "
    'The [flow checks](coverage/first_cell_v1.csv) use synthetic inputs. They add no operating points or product approvals.',
    '',
    'Each row gives the largest normalized cell residual. A pass also requires the applicable geometry, jump and transport checks. The four-triangle entropy wedge has a separate limit.',
    '',
    '| Gate | Case | Source samples | Max residual | Limit | Local check |',
    '| --- | --- | ---: | ---: | ---: | --- |',
    *[f"| {r['gate']} | {r['case']} | {r['samples']} | {r['max_cell_euler_residual'] or '—'} | {r['limit']} | {r['local_check']} |" for r in flow],
    '',
    *wrap(plan['flow_limits'], width=96, break_on_hyphens=False),
    '',
    '### Reproduced operating points',
    '',
    'Each point counts once. The 15 original cases are a subset of the fixed-pressure rows.',
    '',
    '| Study | Points | Solver failures | Region maps | Tubes, marginal | Synthetic signatures | FPA frames |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  pressures = sorted({float(p['ambient_pressure_Pa']) for p in probes if p['suite'] == 'baseline'}, reverse=True)
  fixed = [(f'{pressure:,g} Pa', [p for p in probes if p['suite'] != 'ratio' and float(p['ambient_pressure_Pa']) == pressure]) for pressure in pressures]
  sections = fixed + [(f'Pe/Pa = {ratio:g}', [p for p in probes if p['suite'] == 'ratio' and float(p['exit_to_ambient_pressure_ratio']) == ratio]) for ratio in (0.85, 1., 1.2)]
  if sum(len(points) for _, points in sections) != len(probes):
    raise ValueError('Unreported pressure point')
  ####
  for label, points in [*sections, ('**Total**', probes)]:
    failed = sum(p['solver_status'] == 'numerical_failure' for p in points)
    maps = sum(p['regions'] == 'mapped' for p in points)
    vis = sum(p['visual'] == 'marginal' for p in points)
    sig = sum(p['signature'] == 'synthetic' for p in points)
    lines.append(f'| {label} | {len(points)} | {failed} | {maps} | {vis} | {sig} | 0 |')
  ####
  totals = Counter(p['validity_status'] for p in probes)
  lines += [
    '',
    f"Solver applicability was inside at {totals['inside']} points, marginal at {totals['marginal']} and outside at {totals['outside']}. "
    'These labels apply to the basic solver only.',
    '',
    '### Nozzle results at fixed pressure',
    '',
    'Each fraction counts returned region maps over attempted points. Area ratio and throat area give two views of the same cases.',
    '',
    '| Nozzle parameter | ' + ' | '.join(name for name, _ in fixed) + ' |',
    '| --- |' + ' ---: |' * len(fixed),
  ]
  for key, title in [('area_ratio', 'Exit / throat area'), ('throat_area_m2', 'Throat area (m²)')]:
    for value in sorted({p[key] for p in probes}, key=float):
      cells = [f'{title} = {value}']
      for _, points in fixed:
        subset = [p for p in points if p[key] == value]
        outputs = sum(p['regions'] == 'mapped' for p in subset)
        cells.append(f'{outputs}/{len(subset)}' if subset else '—')
      ####
      lines.append('| ' + ' | '.join(cells) + ' |')
    ####
  ####
  lines += [
    '',
    '### Component evidence outside the sweep',
    '',
    'The generator runs `scripts.validate_product_lanes` on local fixtures. These checks do not qualify new pressure or nozzle groups.',
    '',
    '| Component | Local status | Evidence and limits |',
    '| --- | --- | --- |',
    *[f'| {name} | {status} | {detail} |' for name, status, detail in checks],
    '',
    '### Delivery order and exit criteria',
    '',
    'Deliver the simple region map first. Keep the research checks reproducible while extending visualization. Signature and FPA follow independently.',
    '',
    '| Work | Stage | Close when |',
    '| --- | --- | --- |',
  ]
  for key, (name, stage, gate, _) in plan['gates'].items():
    lines.append(f'| **{key}** {name} | {stage} | {gate} |')
  ####
  lines += ['', END]
  return '\n'.join(lines)
####


def build(plan, probes):
  if tuple(plan['axes']) != AXES or tuple(plan['products']) != PRODUCTS:
    raise ValueError('Unexpected coverage axes or products')
  ####
  if plan['nozzles'].keys() != plan['axes']['nozzle'].keys():
    raise ValueError('Nozzle catalog and coverage axes differ')
  ####
  if any(p['fpa'] != 'no resolved rays' for p in probes):
    raise ValueError('Add an FPA evaluation for the new source before counting its results')
  ####
  if len({p['case_id'] for p in probes}) != len(probes):
    raise ValueError('Duplicate case ID')
  ####
  evidence = [n[2] for n in plan['nozzles'].values()] + [g[3] for g in plan['gates'].values()]
  for item in plan['products'].values():
    for shape in plan['axes']['shape']:
      evidence.extend(item[shape][2:])
    ####
    if item['gate'] not in plan['gates']:
      raise ValueError('Missing product gate')
    ####
  ####
  for name in evidence:
    if name != 'docs/coverage/probes_v1.csv' and not (ROOT / name).is_file():
      raise ValueError(f'Missing evidence: {name}')
    ####
  ####
  rows = list(matrix(plan, probes))
  if any(row['next_gate'] not in plan['gates'] for row in rows):
    raise ValueError('Missing source gate')
  ####
  points = []
  region_cases = []
  polygons = []
  for probe in probes:
    point = dict(probe)
    data = point.pop('region_data')
    point['group'] = '.'.join(group_key(probe))
    points.append(point)
    field = data['field']
    if data['case']['case_id'] != point['case_id'] or (field is not None) != (point['regions'] == 'mapped'):
      raise ValueError(f"Spatial result and case disagree for {point['case_id']}")
    ####
    region_cases.append(dict(data, point=point))
    if field is None:
      continue
    ####
    meta = field['metadata']
    for zone in field['zones']:
      peers = [other for pair in data['overlaps'] if zone['zone_id'] in pair for other in pair if other != zone['zone_id']]
      polygons.append({
        'case_id': point['case_id'], 'result_id': meta['result_id'], 'snapshot_id': meta['snapshot']['snapshot_id'],
        'output_frame_id': meta['output_frame_id'], 'provider_id': meta['provenance']['provider_id'],
        'applicability': meta['applicability']['status'], 'termination_reason': point['termination_reason'],
        'overlaps_zone_ids': ' '.join(peers), **zone,
        'polygon_xr_m': json.dumps(zone['polygon_xr_m'], allow_nan=False, separators=(',', ':')),
      })
    ####
  ####
  master = MASTER.read_text(encoding='utf-8')
  if master.count(START) != 1 or master.count(END) != 1:
    raise ValueError('Master roadmap requires one generated block')
  ####
  from scripts.coverage_first_cell import run_first_cell_checks

  flow = run_first_cell_checks()
  checks = component_checks()
  master = master.split(START)[0] + summary(plan, points, rows, checks, flow) + master.split(END)[1]
  # The offline viewer uses the same row data as the CSV, including all unrun groups.
  fields = list(rows[0])
  def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  ####

  # One record per line keeps changes to the self-contained viewer reviewable.
  payload = (
    '{"plan":' + encode(plan) + ',"checks":' + encode(checks) +
    ',"flow":' + encode(flow) + ',"fields":' + encode(fields) +
    ',"points":[\n' + ',\n'.join(map(encode, points)) +
    '\n],"rows":[\n' + ',\n'.join(encode(list(row.values())) for row in rows) + '\n]}'
  )
  template = (ROOT / 'scripts/coverage_matrix.html').read_text(encoding='utf-8')
  if template.count('/* COVERAGE_DATA */') != 1:
    raise ValueError('Viewer requires a single dataset')
  ####
  region_template = (ROOT / 'scripts/coverage_regions.html').read_text(encoding='utf-8')
  if region_template.count('/* REGION_CASES */') != 1:
    raise ValueError('Region viewer requires a single dataset')
  ####
  # Preserve typed JSON values, including original zone IDs and unrounded vertices.
  region_payload = '[\n' + ',\n'.join(map(encode, region_cases)) + '\n]'
  return {
    MASTER: master,
    COVERAGE / 'regions.html': region_template.replace('/* REGION_CASES */', region_payload),
    COVERAGE / 'regions_v1.csv': csv_text(polygons),
    COVERAGE / 'probes_v1.csv': csv_text(points),
    COVERAGE / 'first_cell_v1.csv': csv_text(flow),
    COVERAGE / 'matrix_v1.csv': csv_text(rows),
    COVERAGE / 'index.html': template.replace('/* COVERAGE_DATA */', payload),
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='compare fresh results without writing')
  args = parser.parse_args()
  sys.path.insert(0, str(ROOT / 'src'))
  from scripts.coverage_probes import run_probes

  plan = json.loads((COVERAGE / 'plan_v1.json').read_text(encoding='utf-8'))
  outputs = build(plan, list(run_probes()))
  stale = []
  for path, content in outputs.items():
    if args.check:
      if not path.exists() or path.read_text(encoding='utf-8') != content:
        stale.append(str(path.relative_to(ROOT)))
      ####
    else:
      path.write_text(content, encoding='utf-8', newline='\n')
    ####
  ####
  if stale:
    print('Stale coverage files:', ', '.join(stale), file=sys.stderr)
    return 1
  ####
  print('Coverage matrix, flow checks, operating points, offline viewers and master roadmap are synchronized.')
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
