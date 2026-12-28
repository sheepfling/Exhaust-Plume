"""Compare forward transport with Tsunoda's mean axial velocity and dye data.

The exit is uniform with no pressure mismatch. Use the equal-density
limit only. Keep observations of the return region, with no model there.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from exhaust_plume.models.plume.counterflow import Penetration
from exhaust_plume.models.plume.full_source import PlumeMixing, RadialMixing
from scripts import digitize_tsunoda_counterflow as study, validate_counterflow_width as widths
from scripts.coverage_matrix import COVERAGE, csv_text
from scripts.validate_counterflow import uniform

READINGS = '83e8342098a18acde93035346e76aae97165fa7ed83ae606340ecb9fd915d28f'
TABLE = study.FOLDER/'comparison.csv'
SUMMARY = study.FOLDER/'summary.csv'
TEMPLATE = Path(__file__).with_name('coverage_counter_profiles.html')
OUTPUT = COVERAGE/'counter_profiles.html'
RIM = RadialMixing().rim_fraction


def profile(model: Penetration, x: float):
  """Mean velocity normalized by exit speed and dye normalized by exit concentration.

  The input to uniform() uses diameter and opposing speed as its two units.
  After the core, the ramp has peak 2*mean/(1+rim) bounded above by one.
  In counterflow its local speed is the remaining impulse times concentration.
  """
  if not 0. <= x <= model.forward_limit_m:
    raise ValueError('No state outside the forward interval')
  ####
  imported = model.imported_at(x)
  peak = min(1., 2./((1.+RIM)*(1.+imported)))
  return dict(velocity=peak*(1.-imported/model.stall_import), concentration=peak)
####


def floor(ratio: float):
  """Smallest centerline reading allowed before the bulk speed cut.

  At unit opposing speed, b <= (ratio-1)/2. Both the concentration
  and remaining impulse are non-increasing in b. This bound is
  independent of where the entrainment law places that section.
  """
  if ratio <= 1.:
    raise ValueError('No forward model for this ratio')
  ####
  f = min(1., 4./((1.+RIM)*(1.+ratio)))
  return dict(concentration=f, velocity=f*(1.+ratio)/(2.*ratio))
####


def _pair(reading, label, model, common):
  signal = reading['signal']
  ratio, zero = float(reading['jet_over_wind']), float(reading['observed_zero_D'])
  x, dx = float(reading['x_D']), float(reading['x_allowance_D'])
  scale = ratio if signal == 'velocity' else 1.
  y, dy = float(reading['observed'])/scale, float(reading['y_allowance'])/scale
  limit = min(model.forward_limit_m, zero)
  valid = x <= limit
  minimum = floor(ratio)[signal]
  contained = x >= dx and x+dx <= min(model.forward_limit_m, zero-.05)
  below = y+dy < minimum if contained else None
  mid = error = low = high = overlap = None
  if valid:
    mid = profile(model, x)[signal]
    error = mid-y
    # Both profiles are non-increasing. Compare the observed symbol's
    # vertical range with the model over its supported horizontal range.
    low = profile(model, min(x+dx, limit))[signal]
    high = profile(model, max(x-dx, 0.))[signal]
    if not 0. < low <= mid <= high <= 1.:
      raise ValueError('Nonmonotone centerline profile')
    ####
    overlap = low <= y+dy and high >= y-dy
  ####
  return dict(signal=signal, jet_over_wind=ratio, stroke=int(reading['stroke']), uptake=label,
              observed_zero_D=zero, speed_cut_D=model.forward_limit_m, x_D=x, observed_over_exit=y,
              x_allowance_D=dx, y_allowance_over_exit=dy, paired=valid, shared=x <= common,
              predicted_over_exit=mid, residual_over_exit=error, model_low=low, model_high=high,
              floor_over_exit=minimum, inside_allowance=contained, below_floor=below,
              symbol_overlaps=overlap, production_claim_allowed=False)
####


def _summary(rows, shared, common):
  field = 'shared' if shared else 'paired'
  keep = [r for r in rows if r[field]]
  if not keep:
    raise ValueError('Profile has no supported observations')
  ####
  errors = [r['residual_over_exit'] for r in keep]
  first = keep[0]
  contained = [r for r in keep if r['inside_allowance'] and (not shared or r['x_D']+r['x_allowance_D'] <= common)]
  return dict(signal=first['signal'], jet_over_wind=first['jet_over_wind'], uptake=first['uptake'],
              domain='common' if shared else 'forward', observed_zero_D=first['observed_zero_D'],
              speed_cut_D=first['speed_cut_D'], markers=len(rows), paired=len(keep),
              withheld=len(rows)-len(keep), mean_residual=mean(errors), mean_absolute=mean(map(abs, errors)),
              peak_absolute=max(map(abs, errors)), symbols_outside=sum(not r['symbol_overlaps'] for r in keep),
              floor_over_exit=first['floor_over_exit'], fully_inside=len(contained),
              below_floor=sum(r['below_floor'] for r in contained),
              production_claim_allowed=False)
####


def compare():
  spec = study.specification()
  raw = study.TARGET.read_bytes()
  if sha256(raw).hexdigest() != READINGS:
    raise ValueError('Review changed Tsunoda readings')
  ####
  records = list(csv.DictReader(raw.decode('ascii').splitlines()))
  if Counter(row['signal'] for row in records) != dict(velocity=204, concentration=193):
    raise ValueError('Expected both complete sets of centerline markers')
  ####
  curves, pairs, summaries = [], [], []
  for ratio, zero in zip(spec['speed_ratios'], spec['observed_zero_D'], strict=True):
    models = dict(default=uniform(ratio, PlumeMixing()),
                  developed=uniform(ratio, PlumeMixing(initial_development=1.)))
    common = min(zero, *(m.forward_limit_m for m in models.values()))
    if list(models) != spec['regimes'] or any(m.impulse_mps != ratio for m in models.values()):
      raise ValueError('Check the two equal-density limits')
    ####
    for label, model in models.items():
      stop = min(zero, model.forward_limit_m)
      grid = [stop*i/128 for i in range(129)]
      node = model.distance_m(2./(1.+RIM)-1.)
      if node < stop:
        grid.append(node)
      ####
      curves.append(dict(jet_over_wind=ratio, uptake=label, speed_cut_D=model.forward_limit_m,
                         observed_zero_D=zero, points=[dict(x_D=x, **profile(model, x)) for x in sorted(grid)]))
      for signal in spec['signals']:
        group = [r for r in records if float(r['jet_over_wind']) == ratio and r['signal'] == signal]
        results = [_pair(r, label, model, common) for r in group]
        pairs.extend(results)
        for shared in (False, True):
          summaries.append(_summary(results, shared, common))
        ####
      ####
    ####
  ####
  return dict(protocol=spec, pairs=pairs, curves=curves, summaries=summaries, production_claim_allowed=False)
####


def fragment(data):
  page = TEMPLATE.read_text(encoding='utf-8')
  slot = '/* JET_PROFILES */'
  if page.count(slot) != 1:
    raise ValueError('Expected one data slot for centerline comparisons')
  ####
  source = json.dumps(data, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c')
  return page.replace(slot, source)+'\n'+widths.fragment()
####


def build():
  data = compare()
  charts = fragment(data)
  page = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">\n'
          '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
          '<title>Opposed jet · Concentration, axial velocity and width</title>\n'
          '<style>body{margin:0 auto;max-width:1070px;padding:20px clamp(10px,3vw,32px);'
          'font:16px/1.5 system-ui;color:#173448;background:#f6f9fa}</style></head>\n'
          '<body><main>'+charts+'</main></body></html>\n')
  return {TABLE: csv_text(data['pairs']), SUMMARY: csv_text(data['summaries']), OUTPUT: page}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, content in build().items():
    if args.check:
      if not path.is_file() or path.read_bytes() != content.encode('utf-8'):
        parser.error('Missing or stale '+path.name)
      ####
    else:
      path.write_bytes(content.encode('utf-8'))
    ####
  ####
####


if __name__ == '__main__':
  main()
####
