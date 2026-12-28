"""Check the assumed full-area nozzle discharge against NASA TP-1207."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.nozzle import calc_area_mach_ratio, solve_mach_from_area_ratio
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import nozzle_attachment as wall
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.coverage_refined import published
from scripts.coverage_shapes import guide
from scripts.coverage_sizes import COLUMNS, LEVELS, size_rows


BASE = COVERAGE.parent/'validation/supplements/nozzle_attachment_v1'
PLAN = BASE/'protocol.json'
TABLE = BASE/'conditions.csv'
POINTS = BASE/'wall_points.csv'
REPORT = BASE/'comparison.json'
VIEW = COVERAGE/'attachment.html'
TEMPLATE = Path(__file__).with_name('coverage_attachment.html')
SIZES = COVERAGE/'plume_estimates_v1.csv'
SOURCE = ('case_id', 'input_digest_sha256', 'source_id', 'nozzle', 'area_ratio', 'lip_angle_deg',
          'throat_m2', 'exit_diameter_m', 'gamma', 'reservoir_Pa', 'reservoir_K', 'geopotential_altitude_km',
          'ambient_Pa', 'ambient_K', 'crosswind_mps', 'design_mach', 'design_pressure_Pa', 'discharge',
          'exit_mach', 'exit_pressure_Pa', 'status', 'route', 'complete_cells', 'shock_end_m',
          'low_temperature_caution', 'uniform_atmosphere_caution')
GAS = ('end_m', 'maximum_diameter_m', 'volume_m3', 'volume_mean_temperature_K', 'volume_mean_pressure_Pa',
       'volume_mean_mach', 'volume_mean_density_kgpm3', 'volume_mean_speed_mps')


def specification():
  body = PLAN.read_bytes()
  plan = json.loads(body)
  if (sha256(body).hexdigest() != 'aff63451a7a8e4436433ac30ea6d2ee7797cc343fcfe6e4010593a14282687fb'
      or plan['production_claim_allowed'] or plan['gamma'] != wall.GAMMA
      or plan['relative_match_tolerance'] != wall.MATCH
      or tuple(plan['design_pressure_ratio']) != wall.PRESSURE_RANGE or tuple(plan['wall_mach']) != wall.MACH_RANGE):
    raise ValueError('Changed nozzle attachment protocol')
  ####
  return plan
####


def reference():
  """Use the published example only as a check on the implementation."""
  mach = solve_mach_from_area_ratio(8.125, wall.GAMMA)
  design = (1.+.2*mach*mach)**3.5
  b = wall.exit_limit(design)
  if abs(b-40.) > 2.:
    raise ValueError('Cannot reproduce the appendix exit check')
  ####
  return dict(mach=mach, design_ratio=design, exit_limit=b, read_from_figure_A3=40.)
####


def _check_guide(rows):
  """Bind sizes and gas columns, including blanks, to the same original inputs."""
  with SIZES.open(encoding='utf-8', newline='') as stream:
    for source, saved in zip(size_rows(rows), csv.DictReader(stream), strict=True):
      if any(saved[k] != ('' if v is None else str(v)) for k, v in source.items()):
        raise ValueError(f"Size table changed at {source['case_id']}")
      ####
    ####
  ####
####


def evaluate(row):
  case = FullPlumeCase.model_validate_json(json.dumps(row['input']), strict=True)
  outlet = discharge(case)
  match = dict(area_ratio=case.geometry.area_ratio, gamma=case.gas.gamma, reservoir_Pa=case.total_pressure_Pa,
               reservoir_K=case.total_temperature_K, ambient_Pa=case.ambient_pressure_Pa,
               ambient_K=case.ambient_temperature_K, exit_diameter_m=outlet.diameter_m, exit_mach=outlet.mach,
               design_pressure_Pa=outlet.design.static_pressure_Pa, exit_pressure_Pa=outlet.pressure_Pa,
               crosswind_mps=case.crosswind_speed)
  if (canonical_digest(case) != row['input_digest_sha256'] or case.family != row['nozzle']
      or outlet.branch != row['discharge'] or any(_round(v) != row[k] for k, v in match.items())):
    raise ValueError('Changed source or discharge at '+row['case_id'])
  ####
  result = wall.assess(case, outlet)
  point = result.point
  wall_geometry = []
  if point is not None:
    contour = case.contour
    if contour is None or result.wall_check != 'candidate':
      raise ValueError('Wall crossing without a nozzle contour')
    ####
    x = point.from_throat_m+contour.throat_station_m
    sample = contour.sample(x)
    if (not isclose(sample.area_ratio_to_throat, calc_area_mach_ratio(point.mach, case.gas.gamma), rel_tol=1.e-10)
        or not isclose(point.density_kgpm3*point.speed_mps*sample.cross_section_area_m2, outlet.mass_flow_kgps,
                       rel_tol=1.e-8)):
      raise ValueError('Inconsistent upstream state at '+row['case_id'])
    ####
    wall_geometry = [[i/96., contour.sample(contour.throat_station_m+
                      i/96.*(contour.exit_station_m-contour.throat_station_m)).wall_radius_m] for i in range(97)]
  ####
  ident = {k: row[k] for k in SOURCE}
  record = dict(**ident, **result.columns(), production_allowed='no')
  gas = [[region[COLUMNS.index(k)] for k in GAS] for region in row['regions']]
  if len(gas) != (len(LEVELS) if row['status'] == 'modeled' else 0):
    raise ValueError('Inconsistent region inventory at '+row['case_id'])
  ####
  return _round(record), gas, _round(wall_geometry)
####


def render(report, columns, rows):
  text = TEMPLATE.read_text(encoding='utf-8')
  marker = '/* ATTACHMENT */'
  if text.count(marker) != 1:
    raise ValueError('Missing attachment study data slot')
  ####
  data = dict(report=report, columns=columns, fields=GAS, levels=LEVELS, rows=rows)
  return text.replace(marker, json.dumps(data, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c'))
####


def assemble(plan, study, records):
  decisions, controls, rows = [], [], []
  for source, (record, gas, outline) in zip(study, records, strict=True):
    if any(source[k] != record[k] for k in SOURCE) or record['production_allowed'] != 'no':
      raise ValueError('Reordered nozzle comparison or changed source fields')
    ####
    decisions.append(record)
    if record['wall_check'] == 'candidate':
      controls.append(record)
    ####
    rows.append([list(record.values()), gas, outline])
  ####
  if len({d['case_id'] for d in decisions}) != 9732 or len(decisions) != 9732:
    raise ValueError('Incomplete nozzle comparison')
  ####
  if any(list(d) != list(decisions[0]) for d in decisions):
    raise ValueError('Inconsistent nozzle record columns')
  ####
  files = {TABLE: csv_text(decisions), POINTS: csv_text(controls)}
  report = _round(dict(protocol_sha256=sha256(PLAN.read_bytes()).hexdigest(), source=plan['source'],
                       estimates_sha256=sha256(SIZES.read_bytes()).hexdigest(),
                       sha256={p.name: sha256(t.encode()).hexdigest() for p, t in files.items()},
                       production_claim_allowed=False, reference=reference(), cases=len(rows),
                       exit=dict(Counter(d['exit_check'] for d in decisions)),
                       wall=dict(Counter(d['wall_check'] for d in decisions)),
                       statuses=dict(Counter(d['status'] for d in decisions)),
                       conflicts=sum(d['conflict'] for d in decisions)))
  files[REPORT] = json.dumps(report, indent=2, allow_nan=False)+'\n'
  files[VIEW] = render(report, list(decisions[0]), rows)
  return files
####


def build():
  plan = specification()
  # The offline page preserves the original seven-trial controls underneath
  # its review. Apply the same fine-grid withdrawals as the visible guide.
  study = published(guide())
  _check_guide(study)
  return assemble(plan, study, map(evaluate, study))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  parser.add_argument('--paper', type=Path, help='Verify the original NASA report against the recorded hash')
  args = parser.parse_args()
  if args.paper is not None and sha256(args.paper.read_bytes()).hexdigest() != specification()['source']['pdf_sha256']:
    raise SystemExit('Changed NASA report')
  ####
  for path, text in build().items():
    if args.check:
      if not path.is_file() or path.read_bytes() != text.encode():
        raise SystemExit(f'Stale nozzle study in {path}')
      ####
    else:
      path.write_text(text, encoding='utf-8')
    ####
  ####
####


if __name__ == '__main__':
  main()
####
