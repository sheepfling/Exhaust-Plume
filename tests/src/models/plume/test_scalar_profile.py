"""A new composition profile must still have the same mass flux, impulse, energy and section owners."""

from __future__ import annotations

from math import isclose

import numpy as np
import pytest
from scipy.integrate import quad

from exhaust_plume.models.plume.full_plume import solve_full_plume
from exhaust_plume.models.plume.full_source import AlignedMixing
from exhaust_plume.models.plume.scalar_profile import WINDOW, comparison_parent, partition, redistribute
from exhaust_plume.products.full_regions import sample_sr
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts import validate_scalar_spreading as slow
from scripts import validate_wind_dilution as wind


@pytest.mark.parametrize('rim', [.0001, .01, .23, .9999])
@pytest.mark.parametrize('a', [1., .7])
def test_velocity_and_tracer_intervals_integrate_both_plateaus(rim, a):
  profile = AlignedMixing(nodes=32, rim_fraction=rim, concentration_edges=(1., .5, .1, .05, .01))
  critical = quad(lambda q: q**a, rim, 1.)[0]/(1.-rim)
  means = np.array([0., .01, .5*(1.+rim), .55, .75, critical, .999999, 1.])
  f, u, w = partition(profile, means, a)
  np.testing.assert_allclose(w.sum(axis=1), 1., atol=1.e-13, rtol=0.)
  for variable, power in ((f, a), (u, 1.)):
    np.testing.assert_allclose((variable*w).sum(axis=1), means, atol=1.e-13, rtol=0.)
    assert np.all((variable >= 0.) & (variable <= 1.))
    assert np.max(np.diff(variable, axis=1)) < 1.e-12
    # Independent integral split at the velocity or concentration plateau,
    # even when it passes through the other field's innermost interval.
    average = quad(lambda q: q**power, rim, 1., epsabs=1.e-14, epsrel=1.e-13)[0]/(1.-rim)
    for mean, values, weights in zip(means, variable, w, strict=True):
      span = min(1., (1.-mean)/(1.-average))
      peak = min(1., mean/average)
      left = 1.
      for v, weight in zip(values, weights, strict=True):
        right = left-weight
        if weight > 0. and span > 0.:
          area = quad(lambda x: peak*min(1., rim+(1.-rim)*x/span)**power, right, left,
                      points=[span] if right < span < left else [], epsabs=1.e-13)[0]
          assert v*weight == pytest.approx(area, abs=2.e-12)
        ####
        left = right
      ####
    ####
  ####
  if a == 1.:
    np.testing.assert_allclose(f, u, atol=1.e-13)
  else:
    assert f[1, 0] < u[1, 0] and f[1, -1] > u[1, -1]
  ####
####


def test_invalid_averages_and_singular_shapes_cannot_create_fields():
  p = AlignedMixing(nodes=16, concentration_edges=(.1,))
  for means, power in (([float('nan')], .7), ([-.1], 1.), ([1.1], .7), ([.5], 0.), ([.5], 1.01)):
    with pytest.raises(ValueError):
      partition(p, np.array(means), power)
    ####
  ####
####


@pytest.mark.parametrize('crosswind', [False, True])
def test_distinct_gas_widths_keep_one_owner_and_do_not_invent_a_new_endpoint(crosswind):
  import json

  if crosswind:
    plan = json.loads(wind.PROTOCOL.read_bytes())
    flow = solve_full_plume(wind.source(plan, 'scalar-control', grid=(64, 321)))
  else:
    plan = json.loads(slow.PROTOCOL.read_bytes())
    flow = slow.launch(plan, plan['cases'][0], False, .06, 64, 321)
  ####
  ref = comparison_parent(flow.case, flow.core, .7)
  assert isclose(ref.end_m, flow.end_m, rel_tol=1.e-6)
  linear, spread = redistribute(ref, 1.), redistribute(ref, .7)
  for q in (linear, spread):
    assert q.stop == WINDOW and q.end_m is None and not q.extent_driver
    assert q.core is ref.core and q.shock_end_m == 0. and q.audit.maximum_error < 1.e-10
    assert q.sections.center_m is ref.sections.center_m
    assert q.sections.entrained_kgps is ref.sections.entrained_kgps
    assert audit_gas(q)['occupied_states'] > 1000
    parts = spatial_inventory(q).regions
    whole, = (r for r in parts if r['part'] == 'retained')
    assert sum(r['volume_m3'] for r in parts if r['part'] == 'band') == pytest.approx(whole['volume_m3'])
    i = len(q.sections.arc_m)//2
    path = float(q.sections.arc_m[i])
    r = q.profile.outer_radius_m[i]
    for j in np.flatnonzero(np.diff(r, prepend=0.) > 0.):
      v = sample_sr(q, path, float(r[j]))
      assert v is not None and v.station == i and v.ring == j
    ####
    with pytest.raises(ValueError, match='reference'):
      redistribute(q, .7)
    ####
  ####
  cuts = [concentration_regions(q, (.1,))[0] for q in (ref, linear, spread)]
  assert cuts[1].last_arc_m == pytest.approx(cuts[0].last_arc_m)
  assert cuts[2].last_arc_m < cuts[1].last_arc_m
####
