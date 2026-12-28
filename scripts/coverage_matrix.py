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
    return 'Profile qualification', 'WP3-N'
  ####
  if gas != 'perfect':
    return 'Chemistry', 'WP3-G'
  ####
  if expansion in ('overHigh', 'underHigh') or ambient == 'upper':
    return 'Pressure limit', 'WP3-P'
  ####
  if shape == 'curved':
    return 'Curved flow qualification', 'WP3-W'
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
    partitions = [p for p in members if p['partition'] == 'unique']
    no_zones = bool(members) and all(p['regions'] == 'no zones' for p in members)
    signature = sum(p['signature'] == 'synthetic' for p in members)
    failures = sum(p['solver_status'] == 'numerical_failure' for p in members)
    n = len(members)
    yield {
      'id': '.'.join(key), **dict(zip(AXES, key, strict=True)), 'scope': plan['nozzles'][nozzle][0],
      'source_gap': gap, 'next_gate': next_gate, 'points': n, 'failures': failures,
      'partition': 'No zones' if no_zones else local_state(n, len(partitions), 'Unique'),
      'partition_outputs': len(partitions),
      'partition_zones': sum(p['partition_zone_count'] for p in partitions),
      'partitions_with_gaps': sum(float(p['partition_gap_m2']) > 0 for p in partitions),
      'partitions_with_overlap': sum(p['partition_overlapping_pairs'] > 0 for p in partitions),
      'regions': 'No zones' if no_zones else local_state(n, region_maps, 'Mapped'),
      'maps_with_gaps': sum(float(p['raw_gap_m2'] or 0) > 0 for p in members),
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


def summary(plan, probes, rows, checks, flow, washed, train, plume, balances, wedges):
  from scripts.coverage_adjustment import summary as adjustment_summary
  from scripts.coverage_coflow import summary as coflow_summary
  from scripts.coverage_counterflow import summary as counterflow_summary
  from scripts.coverage_turnback import summary as turnback_summary
  from scripts.coverage_signed_inlets import summary as signed_summary
  from scripts.coverage_wind_angles import summary as wind_summary
  from scripts.coverage_vehicle import summary as vehicle_summary
  from scripts.validate_counterflow_return import roadmap as return_summary
  from scripts.coverage_local import summary as local_summary
  from scripts.coverage_decay import summary as decay_summary
  from scripts.coverage_mixed import summary as mixed_summary
  from scripts.validate_mixed_cones import summary as cone_summary
  from scripts.validate_mixed_extremes import summary as outer_summary
  from scripts.coverage_sonic_face import summary as inlet_summary
  from scripts.coverage_extent import summary as extent_summary
  from scripts.coverage_fine_pressure import summary as fine_summary
  from scripts.coverage_refined import replacement_summary
  from scripts.coverage_full import roadmap_section
  from scripts.coverage_shear import summary as shear_summary
  from scripts.coverage_sizes import size_summary, survey_overview

  measured = sum(r['points'] > 0 for r in rows)
  mapped = [p for p in probes if p['regions'] == 'mapped']
  overlaps = sum(p['overlapping_pairs'] > 0 for p in mapped)
  clean = [p for p in probes if p['partition'] == 'unique']
  gaps = [float(p['raw_gap_fraction']) for p in mapped if float(p['raw_gap_fraction']) > 0]
  max_error = max(float(p['partition_relative_area_error']) for p in clean)
  empty = sum(p['regions'] == 'no zones' for p in probes)
  blocked = sum(p['regions'] == 'blocked' for p in probes)
  lines = [
    START,
    '',
    f"Screening baseline `{plan['baseline'][:8]}` · {plan['date']}",
    '',
    f"**{len(rows):,} planning groups · {measured} original shock groups · {len(probes)} original shock points · 0 products externally accepted.**",
    '',
    'The original shock study covers steady, straight, equivalent circular nozzles with constant gamma. The integral comparisons below reuse its matched exits.',
    '',
    '| Product | Straight | Curved / washed | Product work |',
    '| --- | --- | --- | --- |',
  ]
  for item in plan['products'].values():
    lines.append(f"| {item['label']} | {item['straight'][0]} | {item['curved'][0]} | {item['gate']} |")
  ####
  lines += [
    '',
    *survey_overview(plume[2], plan['axes']['ambient']),
    *fine_summary(plume[6], plume[7]),
    *replacement_summary(plume[6], plume[2]),
    *decay_summary(plume[8]),
    *mixed_summary(plume[9]),
    *cone_summary(),
    *outer_summary(plume[13]),
    *inlet_summary(*plume[10]),
    *coflow_summary(plume[11]),
    *counterflow_summary(plume[14]),
    *turnback_summary(plume[14]),
    *signed_summary(plume[14]),
    *wind_summary(plume[14]),
    *vehicle_summary(plume[15]),
    *return_summary(),
    *local_summary(plume[12], rows),
    *size_summary(plume[2]),
    '### Seven-trial controls and sensitivity studies',
    '',
    'The following three comparisons freeze the pressure treatment at seven trials to isolate each assumption.',
    'For a train lost on refinement the guide uses the [replacement regions](coverage/refined_regions_v1.csv),',
    '[recovery events](coverage/refined_mixing_v1.csv) and [air intake trials](coverage/refined_shear_v1.csv).',
    'The [original survey](coverage/plume_sizes_v1.csv) retains its inputs and outcomes for comparison.',
    '',
    *extent_summary(plume[6], plume[4]),
    *shear_summary(plume[6], plume[5]),
    *adjustment_summary(plume[6], plume[3]),
    *roadmap_section(*plume[:2]),
    '### Straight first-cell regions',
    '',
    f"**{len(clean)} straight first-cell maps · {sum(p['partition_zone_count'] for p in clean)} regions · "
    f"{empty} matched points without shock zones · {blocked} blocked points.**",
    '',
    '[Sample the maps](coverage/regions.html) · [Clean polygons](coverage/regions_partition_v1.csv) · [Raw polygons](coverage/regions_v1.csv)',
    '',
    f"The clean maps cover {sum(p['regime'] == 'overexpanded' for p in clean)} overexpanded "
    f"and {sum(p['regime'] == 'underexpanded' for p in clean)} underexpanded cases. All stop at one exploratory cell.",
    '',
    f"**{sum(r['partitions_with_overlap'] for r in rows)} overlapping maps and {sum(r['partitions_with_gaps'] for r in rows)} "
    f"maps with gaps after reconstruction.** The largest relative area discrepancy is `{max_error:.3g}`.",
    '',
    f"The raw solver returned {sum(p['zone_count'] for p in mapped)} polygons. "
    f"{overlaps} maps have overlapping interiors. {len(gaps)} have gaps along the final compression.",
    '',
    *([f"Those gaps occupy {min(gaps):.2%} to {max(gaps):.2%} of the original axial/radial section inside the intended slipline.", ''] if gaps else []),
    '### Pressure-matched straight and washed regions',
    '',
    f"**{len(washed)} integral maps · {sum(len(part.zones) for _, _, part in washed):,} bulk regions.** "
    'The integral model uses the actual exit state from each matched nozzle. Each pair uses the same gas and entrainment.',
    '',
    '[Explore swept regions](coverage/washed.html) · [Station states](coverage/washed_regions_v1.csv) · [Solver inputs](coverage/washed_inputs_v1.json)',
    '',
    '| Shape | Matched exits | Wind along y | Regions |',
    '| --- | ---: | ---: | ---: |',
    *[f"| {plan['axes']['shape'][shape]} | {sum(r['bulk_outputs'] for r in rows if r['shape'] == shape)} "
      f"| {wind} m/s | {sum(r['bulk_zones'] for r in rows if r['shape'] == shape)} |"
      for shape, wind in (('straight', 0), ('curved', 50))],
    '',
    'Four prescribed-source controls cover still air, mirrored crosswind and an oblique 3D source. '
    'They stay outside the nozzle counts. The separate integral runs leave the original shock solver outcomes intact.',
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
    '#### Can the first wedge conserve transverse momentum?',
    '',
    'Compare the [same wedge meshes](coverage/wedge_balance_v1.csv) at four',
    'refinements. Each step bisects the characteristic edges and solves',
    'both halves of their compatibility equations. Interpolation alone can',
    'reduce the largest local error while increasing the net transverse',
    'momentum error on the perimeter.',
    '',
    '| Samples | Triangles | Pressure treatment | Worst triangle | Net mass | Net axial momentum | Net transverse momentum | Net energy |',
    '| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |',
    *[f"| {r['samples']} | {r['triangles']:,} | {r['treatment']} | {r['local_peak']:.4g} | "
      f"{r['net_mass']:.4g} | {r['net_axial_momentum']:.4g} | "
      f"{r['net_transverse_momentum']:.4g} | {r['net_energy']:.4g} |"
      for r in wedges if r['samples'] == 33],
    '',
    'The centerline calculation solves for the pressure needed to balance',
    'transverse momentum. The correction varies quadratically across the',
    'two triangles that touch the axis. It vanishes at the original nodes',
    'and along every characteristic. Total pressure and flow direction',
    'are fixed. Recompute the Mach number and independently audit all faces',
    'and the complete perimeter. Values below 1e-11 appear at that floor.',
    '',
    f"Of {len(wedges)//2} corrected cases, "
    f"{sum(r['local_check'] == r['perimeter_check'] == 'pass' for r in wedges if r['treatment'] == 'centerline')} "
    'meet 1% on both comparisons.',
    'The nominal gate applies to individual triangles. The additional',
    'perimeter test uses the same numerical threshold. Nonzero mass, axial',
    'momentum and energy errors remain. The original four triangles keep',
    'their own result. No refined field can supply a chain handoff here.',
    '',
    '#### Which part of the reflected chain fails?',
    '',
    'The [per-cell balances](coverage/reflected_balance_v1.csv) follow a separate planar test',
    'through three cells. Each shock cell contains many small control polygons. The table',
    'compares the largest imbalance in any polygon with that of the complete perimeter.',
    'It uses a common total temperature and normalizes each equation by its own flux scale.',
    'Shared faces must have opposite orientations and cancelling fluxes. The five-point',
    'column changes only the reconstruction of the shock direction. It has no role in',
    'the original acceptance check. Reported bounds have a floor of 1e-11.',
    '',
    '| Samples | Cell | Jump | Five-point jump | Peak mass | Peak axial momentum | Peak transverse momentum | Peak energy | Worst net |',
    '| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    *[f"| {r['samples']} | {r['cell']} | {r['peak_jump_bound']:.3g} | {r['five_point_jump_bound']:.3g} | "
      f"{r['peak_mass_bound']:.3g} | {r['peak_axial_momentum_bound']:.3g} | "
      f"{r['peak_transverse_momentum_bound']:.3g} | {r['peak_energy_bound']:.3g} | "
      f"{max(v for k, v in r.items() if k.startswith('net_')):.3g} |" for r in balances],
    '',
    'At 65 samples the five-point direction brings the maximum jump under 1e-8. The',
    'largest local transverse momentum error in the two continued cells still exceeds',
    'the 1e-7 polygon limit. It occurs beside the shock at the centerline. The 65-sample',
    'calculation is an additional diagnostic. It leaves the count of twelve checks above',
    'unchanged. This planar study does not qualify the circular plumes.',
    '',
    'For the adjacent strip of 64 polygons, hold the perimeter loads and the original',
    'flux scales fixed. The magnitude of each net load divided by the sum of the 64',
    'local scales is a lower bound on the worst normalized error in that equation.',
    'Shared faces cancel in the sum. In both continued cells the transverse bound',
    'exceeds 4.6e-7. Substituting the upstream load only on the incident shock',
    'raises it above 5.1e-7. The next check must vary the strip perimeter loads.',
    'Both comparisons retain the original conservation gate.',
    '',
    '### Shock-train continuation and decay (WP3-T)',
    '',
    *wrap(train['march_summary'], width=96, break_on_hyphens=False),
    '',
    '[View the straight trains](coverage/train.html) · [Section audits by nozzle](coverage/train_march_v1.csv) · '
    '[Cell histories](coverage/train_cycles_v1.csv)',
    '',
    'The annular march solves from the nozzle. Adjacent cells share one complete radial profile.',
    'For decay, every ring must stay within 1% of ambient pressure for two complete cycles.',
    'The sonic guard leaves the endpoint blank. Neither stop establishes core or thermal plume length.',
    '',
    'The [relaxation study](coverage/train_sensitivity_v1.csv) holds T2-A2-G2-under at 64 rings and caps each run at 32 cells.',
    'The coefficient is an uncalibrated assumption. Zero removes the explicit relaxation term.',
    '',
    '| Radial relaxation | Completed cells | Decay distance / D | Stop |',
    '| ---: | ---: | ---: | --- |',
    *[f"| {r['radial_relaxation']:g} | {r['cells']} | {r['shock_train_end_over_D'] or '—'} | `{r['stop']}` |"
      for r in train['controls']],
    '',
    'The [four-grid check](coverage/train_refinement_v1.csv) repeats three selected cases.',
    'An empty distance means the solver stopped before meeting the pressure criterion.',
    '',
    '| Nozzle | Rings | Cells | Last x / D at decay | Stop |',
    '| --- | ---: | ---: | ---: | --- |',
    *[f"| {r['case_id']} | {r['rings']} | {r['cells']} | {r['shock_train_end_over_D'] or '—'} | `{r['stop']}` |"
      for r in train['refinement']],
    '',
    '#### Separate first-cell and reduced-model controls',
    '',
    *wrap(train['summary'], width=96, break_on_hyphens=False),
    '',
    '[Handoff audit by nozzle](coverage/train_handoffs_v1.csv) · [Stopping rules](coverage/train_cutoffs_v1.csv) · '
    '[Reference case](validation/shock_train_component_validation_v1.json)',
    '',
    'The separate near-sonic CJ-UEJ-001 adapter uses unfitted coefficients.',
    'The pressure test applies the same tolerance to amplitude and absolute mean departure for two consecutive cells.',
    'Distance is measured in exit diameters. A cap truncates the calculation.',
    '',
    '| Pressure tolerance | Cell cap | Cells returned | Last end / D | Stop reason |',
    '| ---: | ---: | ---: | ---: | --- |',
    *[f"| {r['pressure_tolerance']:.1%} | {r['max_cells']} | {r['cells']} | {r['last_end_over_D']} | `{r['stop']}` |"
      for r in train['cutoffs']],
    '',
    'The table tests sensitivity to the stopping rule. None of these counts is an observed cell count.',
    '',
    '### Reproduced operating points',
    '',
    'Each point counts once. The 15 original cases are a subset of the fixed-pressure rows.',
    '',
    '| Study | Points | Solver failures | Unique maps | Raw gaps | Raw overlaps | Tubes, marginal | Synthetic signatures | FPA frames |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
  ]
  pressures = sorted({float(p['ambient_pressure_Pa']) for p in probes if p['suite'] == 'baseline'}, reverse=True)
  fixed = [(f'{pressure:,g} Pa', [p for p in probes if p['suite'] != 'ratio' and float(p['ambient_pressure_Pa']) == pressure]) for pressure in pressures]
  sections = fixed + [(f'Pe/Pa = {ratio:g}', [p for p in probes if p['suite'] == 'ratio' and float(p['exit_to_ambient_pressure_ratio']) == ratio]) for ratio in (0.85, 1., 1.2)]
  if sum(len(points) for _, points in sections) != len(probes):
    raise ValueError('Unreported pressure point')
  ####
  for label, points in [*sections, ('**Total**', probes)]:
    failed = sum(p['solver_status'] == 'numerical_failure' for p in points)
    maps = sum(p['partition'] == 'unique' for p in points)
    missing = sum(float(p['raw_gap_m2'] or 0) > 0 for p in points)
    crossed = sum(p['overlapping_pairs'] > 0 for p in points)
    vis = sum(p['visual'] == 'marginal' for p in points)
    sig = sum(p['signature'] == 'synthetic' for p in points)
    lines.append(f'| {label} | {len(points)} | {failed} | {maps} | {missing} | {crossed} | {vis} | {sig} | 0 |')
  ####
  totals = Counter(p['validity_status'] for p in probes)
  lines += [
    '',
    f"Solver applicability was inside at {totals['inside']} points, marginal at {totals['marginal']} and outside at {totals['outside']}. "
    'These labels apply to the basic solver only.',
    '',
    '### Nozzle results at fixed pressure',
    '',
    'Each fraction counts verified single-valued maps over attempted points. Area ratio and throat area give two views of the same cases.',
    '',
    '| Nozzle parameter | ' + ' | '.join(name for name, _ in fixed) + ' |',
    '| --- |' + ' ---: |' * len(fixed),
  ]
  for key, title in [('area_ratio', 'Exit / throat area'), ('throat_area_m2', 'Throat area (m²)')]:
    for value in sorted({p[key] for p in probes}, key=float):
      cells = [f'{title} = {value}']
      for _, points in fixed:
        subset = [p for p in points if p[key] == value]
        outputs = sum(p['partition'] == 'unique' for p in subset)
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
    'Prioritize complete plume dimensions, field quality and the pressure limits of repeated cells. Signature and FPA follow independently.',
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


def build(plan, probes, *, refresh_sizes=False):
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
  partition_rows = []
  for probe in probes:
    point = dict(probe)
    data = point.pop('region_data')
    point['group'] = '.'.join(group_key(probe))
    points.append(point)
    field = data['field']
    if data['case']['case_id'] != point['case_id'] or (field is not None) != (point['regions'] == 'mapped'):
      raise ValueError(f"Spatial result and case disagree for {point['case_id']}")
    ####
    partition = data['partition']
    if (partition is not None) != (point['partition'] == 'unique'):
      raise ValueError(f"Partition and coverage status disagree for {point['case_id']}")
    ####
    if partition is not None:
      if (field is None or partition['source_result_id'] != point['region_result_id']
          or partition['case_id'] != point['case_id'] or len(partition['zones']) != point['partition_zone_count']):
        raise ValueError(f"Partition lost its source for {point['case_id']}")
      ####
      for priority, zone in enumerate(partition['zones'], 1):
        partition_rows.append({
          **{k: v for k, v in partition.items() if k not in ('zones', 'outline_xr_m')},
          'zone_priority': priority, **zone,
          'polygon_xr_m': json.dumps(zone['polygon_xr_m'], allow_nan=False, separators=(',', ':')),
        })
      ####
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
  from exhaust_plume.products._visual_full import inventory_rows, render_full_html
  from exhaust_plume.products._visual_train import render_train_html
  from exhaust_plume.products._visual_washed import render_washed_html, washed_rows
  from scripts.coverage_annular import march_summary, run_annular_study
  from scripts.coverage_first_cell import run_first_cell_checks, wedge_handoffs
  from scripts import coverage_adjustment, coverage_extent, coverage_fine_pressure as fine, coverage_refined as refined
  from scripts import coverage_decay, coverage_mixed, coverage_resolution, coverage_shear, validate_decay_coupling as coupled
  from scripts.coverage_additional import additional
  from scripts.coverage_gas import combined
  from scripts.coverage_sizes import record_coverage, render_sizes, size_rows, sizes as size_guide
  from scripts.coverage_full import FullStudy, overview
  from scripts.coverage_train import cutoff_checks, handoff_checks, train_summary
  from scripts.coverage_washed import run_washed_checks

  washed = list(run_washed_checks())
  inputs = {case.case_id: case.model_dump(mode='json') for _, case, _ in washed}
  if len(inputs) != len(washed):
    raise ValueError('Duplicate integral case ID')
  ####
  # Keep the original shock-solver denominators intact. Join the paired
  # integral runs to their actual nozzle groups in a separate set of columns.
  matched = {p['case_id']: p for p in points if p['regime'] == 'matched'}
  bulk = defaultdict(list)
  stations = []
  for nozzle, case, part in washed:
    group = ''
    if nozzle is not None:
      shape = 'curved' if case.ambient.velocity_mps[1] else 'straight'
      group = '.'.join(group_key({**matched[nozzle.case_id], 'shape': shape}))
      bulk[group].append(part)
    ####
    stations.extend({
      'exit_case_id': nozzle.case_id if nozzle is not None else '', 'group': group, **station,
    } for station in washed_rows(part))
  ####
  for row in rows:
    runs = bulk.pop(row['id'], [])
    row.update(bulk='Unique' if runs else 'Unrun', bulk_outputs=len(runs), bulk_zones=sum(len(p.zones) for p in runs))
  ####
  if bulk or any(f'{key}-{suffix}' not in inputs for key in matched for suffix in ('still', 'wind')):
    raise ValueError('Incomplete or unmapped integral pairs')
  ####

  handoffs = list(handoff_checks(probes))
  whole = FullStudy()
  marches, cycles, controls, records, plots, refinement = run_annular_study(points, rows)
  full_runs, full_cases, full_plots, full_controls = whole.finish(rows)
  # Attach verified controls once. A joint refresh also works from a clean
  # checkout after changing the physical grid or the primary solver.
  if refresh_sizes:
    sizes = coverage_resolution.build(full_cases)
  else:
    sizes = coverage_resolution.RESULT.read_text(encoding='utf-8')
  ####
  coverage_resolution.attach_checks(full_cases, sizes)
  guide = size_guide(full_runs, full_cases)
  extra, supplementary = additional(full_runs, refresh=refresh_sizes)
  guide = combined([*guide, *extra])
  effects = coverage_adjustment.build(guide) if refresh_sizes else coverage_adjustment.OUTPUT.read_text(encoding='utf-8')
  adjustment = coverage_adjustment.bind(guide, effects)
  recovery = coverage_extent.build(guide) if refresh_sizes else coverage_extent.OUTPUT.read_text(encoding='utf-8')
  limits = coverage_extent.bind(guide, recovery)
  uptake = coverage_shear.build(guide) if refresh_sizes else coverage_shear.OUTPUT.read_text(encoding='utf-8')
  shear = coverage_shear.bind(guide, uptake)
  evidence = fine.build(guide) if refresh_sizes else fine.OUTPUT.read_text(encoding='utf-8')
  challenges = fine.bind(guide, evidence)
  if refresh_sizes:
    refined_files = refined.build(guide, challenges, adjustment)
    gas_page = COVERAGE/'gas.html'
    refined_files[gas_page] = refined.reviewed_viewer(gas_page.read_text(encoding='utf-8'),
                                                       json.loads(refined_files[refined.FIELDS]))
  else:
    refined_files = {key: key.read_text(encoding='utf-8') for key in (refined.FIELDS, refined.LIMITS, refined.INTAKE)}
  ####
  estimates, review = refined.projection(guide, challenges, refined_files, adjustment)
  history = coverage_decay.build(estimates) if refresh_sizes else coverage_decay.HISTORY.read_text(encoding='utf-8')
  stop_table, stops = coverage_decay.project(estimates, history)
  if refresh_sizes:
    pair = coupled.inputs(estimates)
    controls_text = csv_text([row for rule in coverage_decay.RULES for row in coupled.calculate(pair, rule)])
  else:
    controls_text = coupled.OUTPUT.read_text(encoding='utf-8')
  ####
  stops['coupled'] = coupled.guide_data(estimates, csv.DictReader(io.StringIO(stop_table)), csv.DictReader(io.StringIO(controls_text)))
  record_coverage(rows, estimates)
  from scripts import coverage_coflow, coverage_counterflow, coverage_local, coverage_opposing_limits, coverage_sonic_face, coverage_turnback
  from scripts import coverage_rear_wind, coverage_signed_inlets, coverage_vehicle
  from scripts import coverage_wind_angles, coverage_wind_models, coverage_wind_sizes
  from scripts import pack_plume_overview, validate_mixed_extremes
  variants = coverage_mixed.roadmap(rows, estimates)
  supplies = list(coverage_mixed.temperature_comparison(variants))
  inlets = coverage_sonic_face.roadmap(rows, estimates)
  following = coverage_coflow.roadmap(rows, estimates)
  opposed = coverage_counterflow.roadmap(rows, following)
  coverage_turnback.roadmap(rows, opposed)
  coverage_signed_inlets.roadmap(rows, opposed)
  coverage_wind_angles.roadmap(rows, opposed)
  wind_sizes = coverage_wind_sizes.build()
  vehicle = coverage_vehicle.roadmap(rows, following, signed_rows=csv.DictReader(io.StringIO(wind_sizes)))
  speeds = {p: p.read_text(encoding='utf-8') for p in (coverage_rear_wind.LIMITS, coverage_rear_wind.TRIALS)}
  coverage_opposing_limits.roadmap(opposed)
  sections = coverage_local.roadmap(rows, estimates)
  outer = validate_mixed_extremes.roadmap(rows, estimates, following)
  plume = (full_runs, full_controls, estimates, adjustment, limits, shear, guide, challenges, stops, variants, inlets,
           following, sections, outer, opposed, vehicle)
  train = {
    'summary': train_summary(handoffs), 'cutoffs': list(cutoff_checks()),
    'march_summary': march_summary(marches), 'controls': controls, 'runs': marches, 'refinement': refinement,
  }
  balances = []
  wedges = []
  flow = run_first_cell_checks(balances=balances, wedges=wedges)
  checks = component_checks()
  master = master.split(START)[0] + summary(plan, points, rows, checks, flow, washed, train, plume, balances, wedges) + master.split(END)[1]
  # The offline viewer uses the same row data as the CSV, including all unrun groups.
  fields = list(rows[0])
  def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  ####

  # One record per line keeps changes to the self-contained viewer reviewable.
  payload = (
    '{"plan":' + encode(plan) + ',"checks":' + encode(checks) +
    ',"full":' + encode(overview(full_runs, full_controls)) + ',"variants":' + encode(variants) +
    ',"inlets":' + encode(inlets[0]) + ',"following":' + encode(following) + ',"local":' + encode(sections) +
    ',"opposed":' + encode(opposed) +
    ',"outer":' + encode(outer) + ',"train":' + encode(train) + ',"flow":' + encode(flow) + ',"fields":' + encode(fields) +
    ',"wedges":' + encode(wedges) + ',"balances":' + encode(balances) + ',"points":[\n' + ',\n'.join(map(encode, points)) +
    '\n],"rows":[\n' + ',\n'.join(encode(list(row.values())) for row in rows) + '\n]}'
  )
  template = (ROOT / 'scripts/coverage_matrix.html').read_text(encoding='utf-8')
  if template.count('/* COVERAGE_DATA */') != 1:
    raise ValueError('Viewer requires a single dataset')
  ####
  region_template = (ROOT / 'src/exhaust_plume/products/coverage_regions.html').read_text(encoding='utf-8')
  if region_template.count('/* REGION_CASES */') != 1:
    raise ValueError('Region viewer requires a single dataset')
  ####
  # Preserve typed JSON values, including original zone IDs and unrounded vertices.
  region_payload = '[\n' + ',\n'.join(map(encode, region_cases)) + '\n]'
  return {
    MASTER: master,
    COVERAGE / 'overview.html': pack_plume_overview.render(coverage_coflow.OUTPUT),
    COVERAGE / 'wind_models.html': coverage_wind_models.build(),
    coverage_wind_sizes.OUTPUT: wind_sizes,
    coverage_rear_wind.REPORT: coverage_rear_wind.render(speeds, signed_rows=csv.DictReader(io.StringIO(wind_sizes))),
    coverage_mixed.COMPARISON: csv_text(variants),
    coverage_mixed.THERMAL: csv_text(supplies),
    coverage_mixed.SUPPLY: coverage_mixed.render_supply(supplies),
    **supplementary,
    **({coverage_resolution.RESULT: sizes, coverage_adjustment.OUTPUT: effects, coverage_extent.OUTPUT: recovery,
        coverage_shear.OUTPUT: uptake, fine.OUTPUT: evidence, coverage_decay.HISTORY: history, **refined_files} if refresh_sizes else {}),
    COVERAGE / 'washed.html': render_washed_html([part for _, _, part in washed]),
    COVERAGE / 'washed_inputs_v1.json': json.dumps(inputs, indent=2, allow_nan=False) + '\n',
    COVERAGE / 'washed_regions_v1.csv': csv_text(stations),
    COVERAGE / 'regions.html': region_template.replace('/* REGION_CASES */', region_payload),
    COVERAGE / 'regions_v1.csv': csv_text(polygons),
    COVERAGE / 'regions_partition_v1.csv': csv_text(partition_rows),
    COVERAGE / 'probes_v1.csv': csv_text(points),
    COVERAGE / 'first_cell_v1.csv': csv_text(flow),
    COVERAGE / 'reflected_balance_v1.csv': csv_text(balances),
    COVERAGE / 'wedge_balance_v1.csv': csv_text(wedges),
    COVERAGE / 'wedge_boundaries_v1.csv': csv_text(list(wedge_handoffs())),
    COVERAGE / 'train_cutoffs_v1.csv': csv_text(train['cutoffs']),
    COVERAGE / 'train_handoffs_v1.csv': csv_text(handoffs),
    COVERAGE / 'full.html': render_full_html(full_cases, full_plots),
    COVERAGE / 'sizes.html': render_sizes(guide, adjustment, limits, shear, review, stops),
    coverage_decay.OUTPUT: stop_table, coupled.OUTPUT: controls_text,
    refined.ESTIMATES: refined.estimates(estimates, challenges),
    COVERAGE / 'plume_sizes_v1.csv': csv_text(list(size_rows(guide))),
    COVERAGE / 'full_plumes_v1.csv': csv_text(full_runs),
    COVERAGE / 'full_regions_v1.csv': csv_text([row for r in full_cases for row in inventory_rows(r)]),
    COVERAGE / 'full_sensitivity_v1.csv': csv_text(full_controls),
    COVERAGE / 'train.html': render_train_html(records, plots),
    COVERAGE / 'train_march_v1.csv': csv_text(marches),
    COVERAGE / 'train_refinement_v1.csv': csv_text(refinement),
    COVERAGE / 'train_cycles_v1.csv': csv_text(cycles),
    COVERAGE / 'train_sensitivity_v1.csv': csv_text(controls),
    COVERAGE / 'matrix_v1.csv': csv_text(rows),
    COVERAGE / 'index.html': template.replace('/* COVERAGE_DATA */', payload),
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='compare fresh results without writing')
  parser.add_argument('--refresh-sizes', action='store_true', help='recompute mixing grids, pressure alternatives and recovery limits from the guide')
  args = parser.parse_args()
  sys.path.insert(0, str(ROOT / 'src'))
  from scripts.coverage_probes import run_probes

  plan = json.loads((COVERAGE / 'plan_v1.json').read_text(encoding='utf-8'))
  outputs = build(plan, list(run_probes()), refresh_sizes=args.refresh_sizes)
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
