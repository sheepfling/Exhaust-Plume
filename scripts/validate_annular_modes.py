"""Linear wave and attenuation checks for the conservative supersonic march.

These are numerical verification problems, separate from experimental validation.
A single infinitesimal radial mode has an analytic pressure envelope. A uniform
nozzle also excites higher modes and must retain the all-ring stopping rule.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from dataclasses import dataclass
from math import ceil, exp, log, pi, sqrt
from typing import Any

import numpy as np
from scipy.special import j1, jn_zeros

from exhaust_plume.models.shock_train import annular
from scripts.coverage_full import _round
from scripts.coverage_matrix import COVERAGE, csv_text

RESULT = COVERAGE/'annular_modes_v1.csv'
ROOT = float(jn_zeros(0, 1)[0])
FRACTION = .2
PERSISTENCE = 2


@dataclass(frozen=True)
class Wave:
  """Fundamental of the linearized march in exit radii."""

  mach: float
  relaxation: float

  @property
  def sigma(self):
    return self.relaxation/(2.*self.mach)
  ####

  @property
  def frequency(self):
    return sqrt(ROOT**2/(self.mach**2-1.)-self.sigma**2)
  ####

  @property
  def period(self):
    return 2.*pi/self.frequency
  ####

  @property
  def retention(self):
    return exp(-self.sigma*self.period)
  ####

  @property
  def cycles(self):
    if not self.sigma:
      return None
    ####
    return ceil(-log(FRACTION)/(self.sigma*self.period))+PERSISTENCE
  ####

  def response(self, x):
    phase = self.frequency*x
    return np.exp(-self.sigma*x)*(np.cos(phase)+(self.sigma/self.frequency)*np.sin(phase))
  ####
####


def _weights(rings):
  """Unperturbed area of each disk interval and its exact J₀ integral over area."""
  r = np.linspace(0., 1., rings+1)
  return np.diff(r**2), 2.*np.diff(r*j1(ROOT*r))/ROOT
####


def _march(wave, rings, error, gamma, uniform, cfl):
  """Start the production RK march once, without restarting at the end of each wave."""
  options = annular.AnnularSettings(rings=rings, radial_relaxation=wave.relaxation, cfl=cfl,
                                    max_cells=24 if wave.relaxation else 8, pressure_tolerance=FRACTION*abs(error),
                                    persistence_cells=PERSISTENCE, max_steps=150000)
  mach = wave.mach
  p = 1./(gamma*mach**2)
  thermal = 1./((gamma-1.)*mach**2)
  area, weight = _weights(rings)
  if uniform:
    pa = p/(1.+error)
    result = annular._march(gamma, mach, 1.+error, np.inf, 0., **options.model_dump())
    dm = area
  else:
    # Smooth eigenfunction averaged on each inlet annulus. Hold entropy and
    # total enthalpy constant, so pressure alone fixes density and axial speed.
    pa = p
    ratio = 1.+error*weight/area
    rho = ratio**(1./gamma)
    u = np.sqrt(1.+2.*thermal*(1.-ratio/rho))
    inverse = 1./(rho*u)
    dm = area/inverse
    state = np.array([inverse, u+p*(ratio-1.)*inverse, np.zeros_like(u)])
    result = annular._advance(options, state, dm, pa, gamma, thermal+.5, float(state[1] @ dm),
                              0., np.inf, 1 if error > 0. else -1, abs(error))
  ####
  return result, pa, dm, thermal+.5
####


def _flux_error(history, pa, dm, h0, gamma):
  """Reconstruct mass in every streamtube, axial thrust and stagnation enthalpy flux."""
  force = None
  peak = 0.
  for block in range(0, len(history), 512):
    r, u, v, p = history[block:block+512].transpose(1, 0, 2)
    areas = np.diff(r**2, axis=1, prepend=0.)
    rho = gamma/(gamma-1.)*p/(h0-.5*(u**2+v**2))
    mass = rho*u*areas
    momentum = (mass*u+(p-pa)*areas).sum(axis=1)
    energy = ((gamma/(gamma-1.)*p+.5*rho*(u**2+v**2))*u*areas).sum(axis=1)
    if force is None:
      force = momentum[0]
    ####
    if not (np.all(areas > 0.) and np.all(mass > 0.) and np.all(momentum > 0.) and np.all(energy > 0.)):
      raise ValueError('Nonpositive section or flux in the weak-wave test')
    ####
    peak = max(peak, np.max(abs(mass/dm-1.)), np.max(abs(momentum/force-1.)), np.max(abs(energy/(h0*dm.sum())-1.)))
  ####
  return float(peak)
####


def diagnose(mach, relaxation, rings, error, *, gamma=1.4, uniform=False, cfl=.55):
  wave = Wave(mach, relaxation)
  (x, data, bounds, stop, rejected), pa, dm, h0 = _march(wave, rings, error, gamma, uniform, cfl)
  count = len(bounds)-1
  if stop not in (annular.AnnularStop.DECAY, annular.AnnularStop.CELLS) or count < 5 or rejected:
    raise ValueError('Incomplete weak pressure calculation')
  ####
  pressure = data[:, 3]/pa-1.
  departures = [float(np.max(abs(pressure[a:b+1]))/abs(error)) for a, b in zip(bounds[:-1], bounds[1:], strict=True)]
  reached = next((i+PERSISTENCE for i in range(len(departures)-PERSISTENCE+1)
                  if max(departures[i:i+PERSISTENCE]) <= FRACTION), None)
  decay = stop == annular.AnnularStop.DECAY
  if reached != (count if decay else None):
    raise ValueError('Pressure stop and consecutive whole-cycle limits disagree')
  ####

  # In the weak limit the radii are the reference inlet radii to leading
  # order. Project onto the fundamental in material coordinates, keeping
  # every higher mode in the actual cycle and decay detector.
  _, weight = _weights(rings)
  signal = pressure @ weight
  signal /= signal[0]
  crossing = np.flatnonzero((signal[1:] < 0.) & (signal[:-1] >= 0.))[:4]
  if len(crossing) != 4 or x[-1] < 4.*wave.period:
    raise ValueError('Missing first four periods')
  ####
  z = x[crossing]-signal[crossing]*np.diff(x)[crossing]/np.diff(signal)[crossing]
  measured = float((z[-1]-z[0])/3.)
  use = x <= 4.*wave.period
  amplitude = float(np.interp(4.*wave.period, x, signal))
  expected = wave.response(x[use])
  flux = _flux_error(data, pa, dm, h0, gamma)
  if not 0. < amplitude < 1.01 or not flux <= 1.e-8:
    raise ValueError('Invalid weak-mode attenuation or flux')
  ####
  observed = amplitude**.25
  return dict(inlet='uniform' if uniform else 'fundamental', mach=mach, gamma=gamma, mismatch=error,
              relaxation=relaxation, rings=rings, cfl=cfl, tolerance=abs(error)*FRACTION, persistence=PERSISTENCE,
              period_D=wave.period/2., measured_D=measured/2., period_error=measured/wave.period-1.,
              retained_per_period=wave.retention, measured_retained=observed, retention_error=observed/wave.retention-1.,
              waveform_error=float(np.max(abs(signal[use]-expected))),
              max_pressure_over_initial=max(departures), threshold_ratio=FRACTION,
              analytic_decay_cells=None if uniform else wave.cycles, stop=stop.value, completed=count,
              decay_cells=reached, maximum_flux_error_bound=max(1.e-11, flux),
              **{f'cycle_{i}_peak_ratio': v for i, v in enumerate(departures, 1)})
####


def cases() -> Iterator[dict[str, Any]]:
  """Near match from either side. Include two halved-step controls and gas changes."""
  for inlet in (False, True):
    for relaxation in (0., .25):
      for rings, cfl in ((32, .55), (64, .55), (128, .55), (192, .55), (192, .275), (256, .55)):
        yield dict(mach=2., relaxation=relaxation, rings=rings, cfl=cfl, error=1.e-4, uniform=inlet)
      ####
    ####
    for gamma, mach in ((1.2, 1.36), (1.4, 2.), (1.4, 4.), (1.67, 6.)):
      for error in (-1.e-4, 1.e-4):
        if mach == 2. and error > 0.:
          continue
        ####
        yield dict(mach=mach, gamma=gamma, error=error, relaxation=.25, rings=128, uniform=inlet)
      ####
    ####
  ####
####


def _verify(row):
  """Fail before exporting if the march loses the linear wave or stops early."""
  fine = row['rings'] >= 128
  if not (abs(row['period_error']) <= .00025 and abs(row['retention_error']) <= (.001 if fine else .01)
          and row['waveform_error'] <= (.004 if fine else .04) and row['maximum_flux_error_bound'] <= 1.e-8):
    raise ValueError('Weak wave outside the period, attenuation, shape or conservation limits')
  ####
  if row['relaxation']:
    if row['decay_cells'] != row['completed'] or row['stop'] != annular.AnnularStop.DECAY.value:
      raise ValueError('Damped wave failed to reach all-ring decay')
    ####
    if row['inlet'] == 'fundamental' and row['decay_cells'] != row['analytic_decay_cells']:
      raise ValueError('Incorrect analytic stopping cycle')
    ####
  elif row['decay_cells'] is not None or row['stop'] != annular.AnnularStop.CELLS.value or row['completed'] != 8:
    raise ValueError('The undamped control must reach its cap without certifying decay')
  ####
####


def render(rows):
  body = []
  for row in rows:
    _verify(row)
    content = {k: v for k, v in row.items() if not k.startswith('cycle_')}
    content.update({f'cycle_{i}_peak_ratio': row.get(f'cycle_{i}_peak_ratio') for i in range(1, 25)})
    body.append(_round(content))
  ####
  return csv_text(body)
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  rows = []
  for params in cases():
    rows.append(diagnose(**params))
    annular._march.cache_clear()
  ####
  text = render(rows)
  if args.check:
    if text != RESULT.read_text(encoding='utf-8'):
      raise ValueError('Stale weak-mode checks')
    ####
  else:
    RESULT.write_text(text, encoding='utf-8')
  ####
  print(f'{len(rows)} weak pressure and attenuation checks, {sum(r["completed"] for r in rows)} cycles')
####


if __name__ == '__main__':
  main()
####
