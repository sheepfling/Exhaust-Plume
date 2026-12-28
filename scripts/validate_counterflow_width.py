"""Test forward contour diameter against Tsunoda and Takei's transverse dye measurements."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from math import e, isfinite, log, sqrt
from pathlib import Path
from statistics import mean

from exhaust_plume.models.plume.full_source import PlumeMixing, RadialMixing
from scripts import digitize_takei_width as study
from scripts.coverage_matrix import csv_text
from scripts.validate_counterflow import uniform

DIGEST = '2eaa0679e989ba2793b54a8adf4a787b2645f6db87febd0bb2b4c27e957a29fb'
TABLE = study.FOLDER/'comparison.csv'
SUMMARY = study.FOLDER/'summary.csv'
RIM = RadialMixing().rim_fraction


def width(ratio: float, imported: float, fraction: float):
  """Return the equal-density diameter in exit diameters.

  For a unit total-mass-flow coordinate w on the entire moving disk,
  d(A/A_exit) = (1+b) a dw / [(a-b) f(w)] at speed ratio a.
  The concentration f is one over a possible central plateau
  followed by a linear decline with w to the rim fraction of its peak.
  """
  if (not isfinite(ratio) or ratio <= 1. or not 0. <= imported <= (ratio-1.)/2.
      or not 0. < fraction <= 1.):
    raise ValueError('Expected a concentration inside the forward model')
  ####
  peak = min(1., 2./((1.+RIM)*(1.+imported)))
  ramp = min(1., 2.*imported/((1.-RIM)*(1.+imported)))
  if fraction > peak:
    return 0.
  ####
  lower = max(peak*RIM, fraction)
  area = 1.-ramp+ramp*log(peak/lower)/(peak*(1.-RIM))
  return sqrt((1.+imported)*ratio*area/(ratio-imported))
####


def limit(ratio, fraction):
  """Width ceiling independent of the uptake rate, for these contours only.

  The area multiplier increases with b. The ramp integral exceeds
  one during the plateau phase. Afterwards log(p/f)/p increases as
  p falls if even the final peak exceeds e*f. Check these sufficient
  conditions before using the endpoint as an upper bound.
  """
  peak = min(1., 4./((1.+RIM)*(1.+ratio)))
  if not RIM < fraction <= peak/e:
    raise ValueError('Contour outside the monotone width test')
  ####
  return width(ratio, (ratio-1.)/2., fraction)
####


def profile_bound(ratio, fraction):
  """Bound the cross-sectional area for any positive forward profile with u=(a-b)f.

  In the mass-flow measure E[f]=1/(1+b). For f>=c, convexity gives
  1/f <= (1+c-f)/c on [c,1], and 1/f <= f/c**2. Both right sides
  are also nonnegative outside that set. Multiplying by the full
  mass-to-area factor, both bounds increase to the speed cut.
  """
  if not isfinite(ratio) or ratio <= 1. or not 0. < fraction <= 1.:
    raise ValueError('Invalid counterflow bound')
  ####
  average = 2./(1.+ratio)
  return sqrt(ratio*min((1.+fraction-average)/fraction, average/fraction**2))
####


def _row(reading, model, name, common):
  a, x, level, zero = (float(reading[q]) for q in ('jet_over_wind', 'x_D', 'dye_fraction', 'observed_zero_D'))
  measured, low, high = (float(reading[q]) for q in ('diameter_D', 'lower_D', 'upper_D'))
  labelled = reading['labelled'] == 'True'
  paired = x <= min(zero, model.forward_limit_m)
  value = error = relative = overlap = None
  if paired:
    value = width(a, model.imported_at(x), level)
    error = value-measured
    relative = error/measured
    overlap = low <= value <= high
  ####
  maximum, bound = limit(a, level), profile_bound(a, level)
  return dict(panel=reading['panel'], jet_over_wind=a, x_D=x, observed_zero_D=zero, dye_fraction=level,
              labelled=labelled, at_outlet_hump=reading['at_outlet_hump'] == 'True',
              uptake=name, speed_cut_D=model.forward_limit_m, inside=paired, scored=paired and labelled,
              shared=x <= common, observed_D=measured, lower_D=low, upper_D=high, predicted_D=value,
              error_D=error, relative_error=relative, overlaps=overlap, ceiling_D=maximum,
              beyond_ceiling=low > maximum if paired else None, profile_bound_D=bound,
              beyond_profile_bound=low > bound if paired else None, production_claim_allowed=False)
####


def _stats(rows, name, selector, category):
  keep = [r for r in rows if r['uptake'] == name and r['inside'] and selector(r)]
  return dict(uptake=name, selection=category, stations=len(keep), panels='/'.join(q['panel'] for q in keep),
              mean_abs_error_D=mean(abs(r['error_D']) for r in keep) if keep else None,
              mean_relative_error=mean(r['relative_error'] for r in keep) if keep else None,
              overlaps=sum(r['overlaps'] for r in keep), beyond_ceiling=sum(r['beyond_ceiling'] for r in keep),
              beyond_profile_bound=sum(r['beyond_profile_bound'] for r in keep), production_claim_allowed=False)
####


def compare():
  spec = study.specification()
  raw = study.TARGET.read_bytes()
  if sha256(raw).hexdigest() != DIGEST:
    raise ValueError('Review changed dye contour readings')
  ####
  readings = list(csv.DictReader(raw.decode('ascii').splitlines()))
  if [r['panel'] for r in readings] != [q['panel'] for q in spec['frames']]:
    raise ValueError('Missing dye contour')
  ####
  records = []
  labels = spec['comparison']['models']
  for r in readings:
    a = float(r['jet_over_wind'])
    models = (uniform(a, PlumeMixing()), uniform(a, PlumeMixing(initial_development=1.)))
    common = min(float(r['observed_zero_D']), *(m.forward_limit_m for m in models))
    records.extend(_row(r, m, name, common) for m, name in zip(models, labels, strict=True))
  ####
  subsets = {
    'labelled': lambda r: r['labelled'],
    'shared-labels': lambda r: r['labelled'] and r['shared'],
    'without-outlet-hump': lambda r: r['labelled'] and not r['at_outlet_hump'],
    'inferred': lambda r: not r['labelled'],
  }
  stats = [_stats(records, name, subset, category)
           for name in labels for category, subset in subsets.items()]
  return dict(rows=records, summary=stats, production_claim_allowed=False)
####


def fragment():
  page = Path(__file__).with_name('coverage_counter_width.html').read_text(encoding='utf-8')
  slot = '/* WIDTH_TRIALS */'
  if page.count(slot) != 1:
    raise ValueError('Expected one width data slot')
  ####
  return page.replace(slot, json.dumps(compare(), separators=(',', ':'), allow_nan=False).replace('<', r'\u003c'))
####


def build():
  data = compare()
  return {TABLE: csv_text(data['rows']), SUMMARY: csv_text(data['summary'])}
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, contents in build().items():
    if args.check:
      if not path.is_file() or path.read_bytes() != contents.encode('utf-8'):
        parser.error('Missing or stale '+path.name)
      ####
    else:
      path.write_bytes(contents.encode('utf-8'))
    ####
  ####
####


if __name__ == '__main__':
  main()
####
