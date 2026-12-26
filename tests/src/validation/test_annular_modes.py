"""Analytic cross-checks on the pressure train with and without transverse damping."""

from __future__ import annotations

import csv
from math import ceil, exp, log, pi, sqrt

import numpy as np
import pytest

from scripts import validate_annular_modes as modes


def test_wave_table_period_attenuation_and_first_two_complete_weak_cycles():
  with modes.RESULT.open(encoding='utf-8') as stream:
    rows = list(csv.DictReader(stream))
  ####
  assert len(rows) == 38
  assert sum(int(row['completed']) for row in rows) == 373
  uniform_counts = []
  losses = []
  for row, case in zip(rows, modes.cases(), strict=True):
    uniform = case['uniform']
    assert row['inlet'] == ('uniform' if uniform else 'fundamental')
    for key in ('mach', 'rings', 'relaxation'):
      assert float(row[key]) == case[key]
    ####
    assert float(row['gamma']) == case.get('gamma', 1.4)
    assert float(row['cfl']) == case.get('cfl', .55)
    assert float(row['mismatch']) == case['error']
    assert float(row['tolerance']) == 2.e-5 and float(row['threshold_ratio']) == .2
    assert int(row['persistence']) == 2

    # Known first zero of J0. Use diameter units here.
    mach = case['mach']
    attenuation = case['relaxation']/mach
    length = 2.*pi/sqrt(4.*2.404825557695773**2/(mach**2-1.)-attenuation**2)
    retained = exp(-attenuation*length)
    assert float(row['period_D']) == pytest.approx(length, rel=5.e-8)
    assert float(row['retained_per_period']) == pytest.approx(retained, rel=5.e-8)
    assert float(row['measured_D']) == pytest.approx(length, rel=.00025)
    fine = case['rings'] >= 128
    assert float(row['measured_retained']) == pytest.approx(retained, rel=.001 if fine else .01)
    assert float(row['waveform_error']) < (.004 if fine else .04)
    assert float(row['maximum_flux_error_bound']) <= 1.e-11
    count = int(row['completed'])
    peaks = [row[f'cycle_{i}_peak_ratio'] for i in range(1, 25)]
    assert not any(peaks[count:])
    values = list(map(float, peaks[:count]))
    assert max(values) == float(row['max_pressure_over_initial'])
    reached = [n for n in range(2, count+1) if max(values[n-2:n]) <= .2]
    if attenuation:
      assert row['stop'] == 'pressure-oscillation-decayed'
      assert reached == [count] == [int(row['decay_cells'])]
      if uniform:
        assert not row['analytic_decay_cells']
        if mach == 2. and case['error'] > 0.:
          uniform_counts.append(count)
        ####
      else:
        assert count == int(row['analytic_decay_cells']) == ceil(log(.2)/log(retained))+2
      ####
    else:
      assert not reached and not row['decay_cells'] and not row['analytic_decay_cells']
      assert count == 8 and row['stop'] == 'max-cell-limit'
      if not uniform and case['cfl'] == .55:
        losses.append(1.-float(row['measured_retained']))
      ####
    ####
  ####
  assert uniform_counts == [11, 12, 14, 14, 14, 14]
  assert all(a > b > 0. for a, b in zip(losses[:-1], losses[1:], strict=True))
  assert losses[-1] < losses[0]/60.
####


def test_material_projection_and_wave_response():
  a, w = modes._weights(64)
  assert a.sum() == pytest.approx(1.)
  assert np.all((w > 0.) & (w < a))
  assert w.sum() == pytest.approx(.43175480701968)
  wave = modes.Wave(2., 0.)
  assert wave.period/2. == pytest.approx(2.2626997)
  assert wave.cycles is None
  assert np.allclose(wave.response(np.arange(4)*wave.period/2.), [1., -1., 1., -1.])
  damped = modes.Wave(2., .25)
  assert damped.cycles == 8
  assert damped.response(4.*damped.period) == pytest.approx(damped.retention**4)
####


@pytest.mark.parametrize('uniform, relaxation', [(False, .25), (True, .25), (False, 0.)])
def test_production_march_and_fail_closed_controls(uniform, relaxation):
  row = modes.diagnose(2., relaxation, 32, .0001, uniform=uniform)
  modes._verify(row)
  with pytest.raises(ValueError, match='attenuation'):
    modes._verify(dict(row, retention_error=.1))
  ####
  with pytest.raises(ValueError):
    modes._verify(dict(row, completed=row['completed']+1))
  ####
  if relaxation and not uniform:
    with pytest.raises(ValueError, match='analytic stopping'):
      modes._verify(dict(row, analytic_decay_cells=5))
    ####
  ####
####
