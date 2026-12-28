"""Compare the fully developed and developing shear assumptions with measured penetration.

These are circular, constant-density jets. The calculation is a diagnostic
of the bulk impulse scale against mean axial stagnation, not a qualification
of the forward boundary or the returning flow.
"""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from math import isclose
from statistics import median

from exhaust_plume.models.plume.counterflow import Penetration
from exhaust_plume.models.plume.full_source import PlumeMixing
from scripts.coverage_matrix import csv_text
from scripts.digitize_bernero_counterflow import TARGET
from scripts.digitize_margason_counterflow import TARGET as WAKE

PHOTO_COMPARISON = WAKE.with_name('comparison.csv')
WAKE_DIGEST = 'f0fa07ef513fca12d61403df84b45c1f15a1904004a3ea687d5fdc615c450ee0'
COMPARISON = TARGET.with_name('comparison.csv')
DIGEST = '5ac95abd906089247fb98ece55022603442bbae9763c1498f1a11037c164dca4'


def uniform(ratio: float, settings: PlumeMixing) -> Penetration:
  """Normalize lengths by D and velocities by the speed of the opposing air.

  Equal density gives m = rho pi D^2 j/4. Use the jet diameter for
  development, no pressure mismatch, plug inflow and no virtual origin.
  """
  if ratio <= 1.:
    raise ValueError('No interval above the opposing speed')
  ####
  integral = ratio**2/(6.*settings.shear_coefficient*(ratio+1.))
  return Penetration(1., ratio, settings.development_diameters, settings.initial_development, integral, 1.)
####


def compare():
  data = TARGET.read_bytes()
  if sha256(data).hexdigest() != DIGEST:
    raise ValueError('Counterflow measurements changed')
  ####
  rows = []
  for entry in csv.DictReader(data.decode('ascii').splitlines()):
    ratio, observed = float(entry['jet_over_wind']), float(entry['penetration_D'])
    values = {}
    for name, mix in (('default', PlumeMixing()), ('developed', PlumeMixing(initial_development=1.))):
      z = uniform(ratio, mix) if ratio > 1. else None
      prediction = z.zero_impulse_m if z else None
      limit = z.forward_limit_m if z else None
      if z and not isclose(z.imported_at(z.forward_limit_m), z.forward_import, rel_tol=1.e-9):
        raise ValueError('Cold-jet forward distance failed the impulse balance')
      ####
      values[name+'_zero_impulse_D'] = round(prediction, 5) if prediction else None
      values[name+'_forward_limit_D'] = round(limit, 5) if limit else None
      values[name+'_relative_error'] = round(prediction/observed-1., 6) if prediction else None
      values[name+'_before_observed'] = limit < observed if limit else None
    ####
    rows.append(dict(entry, **values, production_claim_allowed=False))
  ####
  return rows
####


def wake():
  """Compare upstream extent of a visible tracer separately from mean stagnation.

  NASA used sqrt(q_air/q_exit). For the uniform cold comparison only, the
  inverse is the jet speed divided by the opposing speed. Use an additive
  reading allowance of six pixels and the largest reported ratio error
  as a sensitivity test. This is not a statistical uncertainty interval.
  """
  raw = WAKE.read_bytes()
  if sha256(raw).hexdigest() != WAKE_DIGEST:
    raise ValueError('Visible jet markers changed')
  ####
  rows = []
  for point in csv.DictReader(raw.decode('ascii').splitlines()):
    v, y = float(point['effective_ratio']), float(point['visible_advance_D'])
    delta_v, delta_y = .03*v+6./2208., 6.*35./1552.
    fast, base, slow = [uniform(1./u, PlumeMixing()) for u in (v-delta_v, v, v+delta_v)]
    if not (slow.zero_impulse_m < base.zero_impulse_m < fast.zero_impulse_m
            and slow.forward_limit_m < base.forward_limit_m < fast.forward_limit_m):
      raise ValueError('Reversed penetration scale')
    ####
    point_check = 'longer' if slow.zero_impulse_m > y+delta_y else 'shorter' if fast.zero_impulse_m < y-delta_y else 'overlap'
    rows.append(dict(mark=int(point['mark']), effective_ratio=v, jet_over_wind=round(1./v, 4), visible_advance_D=y,
                     default_forward_limit_D=round(base.forward_limit_m, 5), default_zero_impulse_D=round(base.zero_impulse_m, 5),
                     relative_difference=round(base.zero_impulse_m/y-1., 6), forward_before_observed=base.forward_limit_m < y,
                     min_advance_D=round(y-delta_y, 4), max_advance_D=round(y+delta_y, 4),
                     min_forward_D=round(slow.forward_limit_m, 4), max_forward_D=round(fast.forward_limit_m, 4),
                     min_zero_D=round(slow.zero_impulse_m, 4), max_zero_D=round(fast.zero_impulse_m, 4),
                     zero_sensitivity=point_check, production_claim_allowed=False))
  ####
  return rows
####


def summarize(rows):
  active = [r for r in rows if r['default_zero_impulse_D'] is not None]
  large = [r for r in active if float(r['jet_over_wind']) >= 5.]
  return dict(observed=len(rows), compared=len(active), large=len(large),
              beyond=sum(not r['default_before_observed'] for r in active),
              high=sum(r['default_relative_error'] > 0 for r in active),
              median_error=median(abs(r['default_relative_error']) for r in active),
              large_median_error=median(abs(r['default_relative_error']) for r in large),
              large_developed_error=median(abs(r['developed_relative_error']) for r in large))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  records = compare()
  photos = wake()
  for path, rows in ((COMPARISON, records), (PHOTO_COMPARISON, photos)):
    content = csv_text(rows)
    if args.check:
      if not path.is_file() or path.read_text(encoding='utf-8') != content:
        parser.error('Stale counterflow comparison in '+str(path))
      ####
    else:
      path.write_text(content, encoding='utf-8')
    ####
  ####
  print('Photographic wake', len(photos), 'median absolute difference', median(abs(p['relative_difference']) for p in photos))
  print(summarize(records))
####


if __name__ == '__main__':
  main()
####
