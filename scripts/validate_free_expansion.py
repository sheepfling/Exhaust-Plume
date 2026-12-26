"""Compare sonic vacuum windows with a characteristics fit and separate probe data."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import cos, pi, sqrt, tan
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import brentq

from exhaust_plume.models.plume.full_core import _expansion
from exhaust_plume.models.plume.full_expansion import angular_expansion
from exhaust_plume.models.plume.full_source import discharge
from exhaust_plume.products.full_regions import sample_sr, solve_full_plume
from scripts.coverage_expansion import windows
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

DIR = COVERAGE.parent/'validation/supplements/ashkenas_sherman_free_expansion_v1'
PROTOCOL = DIR/'protocol.json'
MARKERS = DIR/'markers.json'
OUTPUT = COVERAGE/'expansion_reference_v1.csv'
PAGE = COVERAGE/'expansion_reference.html'
TEMPLATE = Path(__file__).with_name('coverage_expansion_reference.html')


def observations(plan):
  """Map marker centers to radii and Mach numbers using local tick spacing."""
  frame = json.loads(MARKERS.read_bytes())
  left, right = np.array(frame['left_y']), np.array(frame['right_y'])
  upper, lower = np.array(frame['upper_x']), np.array(frame['lower_x'])
  delta = frame['pixel_sensitivity']

  def recover(a, b):
    # Rectify skew with local ticks, including the stretched 10 to 11
    # interval. Constrain dots on the frame to the printed axis range.
    radius, mach = 0., 3.
    for _ in range(4):
      ticks = left+(right-left)*(radius/3)
      mach = np.interp(b, ticks, frame['mach'])
      fraction = (b-ticks[0])/(ticks[-1]-ticks[0])
      radius = np.interp(a, upper+(lower-upper)*fraction, frame['radius_D'])
    ####
    return float(radius), float(mach)
  ####

  for entry in plan['experiment']['rows']:
    symbols = frame['series'][entry['shape']]
    if len(symbols) != entry['count']:
      raise ValueError('Missing markers in Figure 4')
    ####
    for a, b in symbols:
      radius, mach = recover(a, b)
      corners = [recover(a+i, b+j) for i in (-delta, delta) for j in (-delta, delta)]
      yield dict(x_D=entry['x_over_D'], shape=entry['shape'], marker_x=a, marker_y=b, r_D=radius, mach=mach,
                 r_D_min=min(r for r, _ in corners), r_D_max=max(r for r, _ in corners),
                 mach_min=min(m for _, m in corners), mach_max=max(m for _, m in corners))
    ####
  ####
####


def characteristics(plan):
  """Two-term centerline approximation and the half-density cone at fixed x."""
  p = plan['theory']
  angle = brentq(lambda theta: (cos(theta)*cos(pi*theta/(2*p['phi_radians'])))**2-.5, 0., pi/2)
  for x in p['axial_x_over_D']:
    if x <= p['x_over_D_min_exclusive']:
      raise ValueError('Outside the two-term fit')
    ####
    dx = x-p['x0_over_D']
    b = p['A']*dx**.4
    mach = b-3/b
    yield x, dict(mach=mach, density_ratio=(1.2/(1+.2*mach**2))**2.5, half_density_width_D=2*dx*tan(angle))
  ####
####


def score(rows, metric):
  chosen = [r for r in rows if r['metric'] == metric]
  errors = np.array([r['relative_error'] for r in chosen if r['relative_error'] is not None])
  if not len(errors):
    raise ValueError('No retained samples for '+metric)
  ####
  return dict(count=len(errors), outside=len(chosen)-len(errors), bias=float(errors.mean()),
              rms=sqrt(float(errors@errors)/len(errors)), largest=float(np.max(abs(errors))))
####


def compare(case, plan, points, angular):
  if angular:
    case = case.with_angular_expansion()
  ####
  flow = solve_full_plume(case)
  if case.gas.gamma != 1.4 or flow.core.source.branch != 'sonic' or case.ambient_pressure_Pa != 0.:
    raise ValueError('The reference applies to sonic circular launches at gamma 1.4')
  ####
  if flow.end_m is not None or flow.stop != 'density-window' or case.extent.free_density_ratio != .0001:
    raise ValueError('Expected an unmixed density window')
  ####
  diameter = flow.core.source.diameter_m
  for rings, stations in plan['resolutions']:
    fine = case.model_copy(update={'march': case.march.model_copy(update={'rings': rings}), 'verification_rings': ()})
    source = discharge(fine)
    if rings == case.march.rings:
      s = flow.core.sections
    elif angular:
      s, stop, _ = angular_expansion(fine, source, stations)
      if stop != 'density-window':
        raise ValueError('Angular comparison ended prematurely')
      ####
    else:
      s = _expansion(fine, source, case.extent.free_density_ratio, stations=stations)
    ####
    if s is None or s.mach.shape != (stations, rings):
      raise ValueError('Unexpected size of the retained window')
    ####
    if not angular and not np.allclose(s.density_kgpm3, s.density_kgpm3[:, :1], atol=0.):
      raise ValueError('Uniform density required for the rim estimator')
    ####
    radii = s.outer_radius_m/diameter
    ring_mach, rho = s.mach, s.density_kgpm3
    axial = s.x_m/diameter
    radius = s.outer_radius_m[:, -1]/diameter
    mach = s.mach[:, 0]
    density = s.density_kgpm3[:, 0]/source.density_kgpm3

    def row(x, r, metric, expected, values, observation=None) -> dict[str, Any]:
      if x < 0 or x > axial[-1]:
        raise ValueError('Reference station outside the retained window')
      ####
      rim = float(np.interp(x, axial, radius))
      occupied = r is None or r <= rim
      if angular and occupied and metric in ('radial_mach', 'half_density_width_D'):
        j = int(np.searchsorted(axial, x))
        f = (x-axial[j-1])/(axial[j]-axial[j-1])
        walls = radii[j-1]*(1-f)+radii[j]*f
        if r is not None:
          k = min(len(walls)-1, int(np.searchsorted(walls, r)))
          values = ring_mach[:, k]
        else:
          local = rho[j-1]*(1-f)+rho[j]*f
          included = local >= .5*local[0]
          if not included[0] or np.any(np.diff(included.astype(int)) > 0):
            raise ValueError('Disconnected half-density region')
          ####
          values = 2*radii[:, included.sum()-1]
        ####
      ####
      predicted = float(np.interp(x, axial, values)) if occupied else None
      nearest = None
      if rings == case.march.rings and metric in ('mach', 'radial_mach'):
        native = sample_sr(flow, x*diameter, (r or 0.)*diameter)
        if (native is not None) != occupied:
          raise ValueError('Inconsistent point ownership')
        ####
        if native is not None:
          nearest = native.mach
        ####
      ####
      read = observation or {}
      return dict(
        case_id=case.case_id, model='angular' if angular else 'uniform', rings=rings, stations=stations, exit_diameter_m=diameter,
        reference='figure-4' if observation else 'characteristics', x_D=x, r_D=r,
        metric=metric, reference_value=expected, predicted=predicted, rim_radius_D=rim, inside=occupied,
        relative_error=(predicted/expected-1) if predicted is not None else None,
        nearest_mach=nearest, read_min=read.get('mach_min'), read_max=read.get('mach_max'),
      )
    ####

    for x, theory in characteristics(plan):
      yield row(x, None, 'mach', theory['mach'], mach)
      yield row(x, None, 'density_ratio', theory['density_ratio'], density)
      yield row(x, None, 'half_density_width_D', theory['half_density_width_D'], 2*radius)
    ####
    for point in points:
      yield row(point['x_D'], point['r_D'], 'radial_mach', point['mach'], mach, point)
    ####
  ####
####


def comparison(*, angular=False):
  plan = json.loads(PROTOCOL.read_bytes())
  points = list(observations(plan))
  primary = plan['primary']
  names = [primary, *plan['scale_controls']]
  sources = {case.case_id: case for _, _, case in windows() if case.case_id in names}
  rows = [row for name in names for row in compare(sources[name], plan, points, angular)]
  if angular:
    names = [name+'-angular' for name in names]
    primary = names[0]
  ####
  scores = []
  for name in names:
    for rings, _ in plan['resolutions']:
      selected = [r for r in rows if r['case_id'] == name and r['rings'] == rings]
      scores.append(dict(case_id=name, rings=rings,
                         metrics={metric: score(selected, metric) for metric in sorted({r['metric'] for r in selected})}))
    ####
  ####
  samples = [r for r in rows if r['case_id'] == primary and r['rings'] == plan['resolutions'][0][0]]
  radial = []
  for series in plan['experiment']['rows']:
    x = series['x_over_D']
    line = [r for r in samples if r['x_D'] == x and r['metric'] == 'radial_mach']
    interior = [r for r in line if r['inside']]
    if not interior or interior[0]['r_D'] > .01:
      raise ValueError('The axis must be present')
    ####
    axis, edge = interior[0], interior[-1]
    radial.append(dict(x_D=x, count=len(interior), outside=len(line)-len(interior),
                       last_r_D=edge['r_D'], observed_change=edge['reference_value']-axis['reference_value'],
                       calculated_change=edge['predicted']-axis['predicted'],
                       minimum_change=edge['read_min']-axis['read_max'], maximum_change=edge['read_max']-axis['read_min']))
  ####
  summary = dict(primary=primary, protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),
                 marker_sha256=sha256(MARKERS.read_bytes()).hexdigest(), checks=scores, profiles=radial)
  return _round(points), _round(rows), _round(summary)
####


def build():
  points, rows, summary = comparison()
  _, candidates, added = comparison(angular=True)
  primary = [r for r in rows+candidates if r['case_id'] in (summary['primary'], added['primary'])]
  template = TEMPLATE.read_text(encoding='utf-8')
  data = json.dumps({'rows': primary, 'uniform': summary, 'angular': added}, allow_nan=False, separators=(',', ':'))
  if template.count('/* FREE_REFERENCE */') != 1:
    raise ValueError('Check reference payload marker')
  ####
  return {
    DIR/'observations.csv': csv_text(points),
    DIR/'uniform.json': json.dumps(summary, allow_nan=False, indent=2)+'\n',
    DIR/'angular.json': json.dumps(added, allow_nan=False, indent=2)+'\n',
    OUTPUT: csv_text(rows+candidates), PAGE: template.replace('/* FREE_REFERENCE */', data.replace('<', r'\u003c')),
  }
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true', help='Recompute all comparisons without writing')
  args = parser.parse_args()
  for path, data in build().items():
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != data:
        raise SystemExit(f'{path.name} is stale. Run python3 -m scripts.validate_free_expansion')
      ####
    else:
      path.write_text(data, encoding='utf-8', newline='\n')
    ####
  ####
  print('Sonic free-jet reference, radial measurements and computed windows are synchronized.')
####


if __name__ == '__main__':
  main()
####
