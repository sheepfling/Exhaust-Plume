"""Independent geometry and state checks for local exhaust concentration regions."""

from __future__ import annotations

import json
from math import pi
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.products.full_regions import FullPlumeCase, dimensions, sample_sr, solve_full_plume
from exhaust_plume.products.plume_concentration import CONCENTRATIONS, concentration_regions

FIXTURE = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'


def _flow(**updates):
  raw = json.loads(FIXTURE.read_bytes())
  raw['march']['rings'] = 16
  raw['verification_rings'] = []
  raw.update(updates)
  return solve_full_plume(FullPlumeCase.model_validate_json(json.dumps(raw)))
####


@pytest.mark.parametrize('mode', ['straight', 'wind', 'uniform', 'subsonic', 'opening', 'vacuum'])
def test_region_agrees_with_occupied_ring_states_at_edges_and_midplanes(mode):
  controls = {
    'straight': {'wind_mps': (0., 0., 0.)}, 'wind': {'wind_mps': (0., -30., 40.)}, 'uniform': {'profile': None},
    'subsonic': {'ambient_pressure_Pa': 1.e6, 'wind_mps': (0., 1., 0.)},
    'opening': {'geometry': {'family': 'circular-convergent', 'throat': {'area_m2': .01}}},
    'vacuum': {'ambient_pressure_Pa': 0., 'wind_mps': (0., 0., 0.)},
  }
  flow = _flow(**controls[mode])
  s = flow.sections
  full = dimensions(s)
  groups = concentration_regions(flow, (1., .5, .1, .013, .01, 1.e-8))
  assert groups[-1].volume_m3 == pytest.approx(full.volume_m3, rel=1.e-9)
  assert groups[-1].maximum_diameter_m == full.maximum_diameter_m
  assert groups[-1].last_arc_m == full.path_length_m
  for strong, weak in zip(groups, groups[1:], strict=False):
    assert np.all(strong.radius_m <= weak.radius_m)
    assert np.all(strong.upstream_mid_radius_m <= weak.upstream_mid_radius_m)
    assert np.all(strong.downstream_mid_radius_m <= weak.downstream_mid_radius_m)
    assert 0 < strong.volume_m3 <= weak.volume_m3
    assert 0 < strong.maximum_diameter_m <= weak.maximum_diameter_m
    assert 0 < strong.last_arc_m <= weak.last_arc_m
  ####
  for region in groups:
    if mode == 'vacuum':
      assert region.volume_m3 == pytest.approx(full.volume_m3, rel=1.e-12)
    ####
    changed = np.flatnonzero(region.downstream_mid_radius_m != region.upstream_mid_radius_m)
    sample = np.unique(np.r_[changed, np.linspace(0, len(s.arc_m)-2, 12, dtype=int)])
    for i in sample:
      for t in (0., .25, .5, .75, 1.):
        arc = float((1-t)*s.arc_m[i]+t*s.arc_m[i+1])
        r = region.radius_at(arc)
        state = sample_sr(flow, arc, r)
        assert state is not None
        assert (state.exhaust_mass_fraction >= region.mass_fraction*(1.-1.e-14)) == (r > 0.)
        beyond = sample_sr(flow, arc, r+max(1.e-8*r, 1.e-10))
        if beyond is not None:
          assert beyond.exhaust_mass_fraction < region.mass_fraction
        ####
        if t == .5:
          assert r == pytest.approx(region.downstream_mid_radius_m[i], abs=1.e-10)
        ####
      ####
    ####
  ####
####


def test_straight_volume_matches_sum_of_half_chord_frusta():
  flow = _flow(wind_mps=(0., 0., 0.))
  dx = np.diff(flow.sections.arc_m)
  for region in concentration_regions(flow):
    a, b = region.radius_m[:-1], region.upstream_mid_radius_m
    c, d = region.downstream_mid_radius_m, region.radius_m[1:]
    volume = pi/6*np.sum(dx*(a*a+a*b+b*b+c*c+c*d+d*d))
    assert region.volume_m3 == pytest.approx(volume, rel=1.e-12)
  ####
####


def test_mean_threshold_and_transport_width_are_distinct_from_local_boundary():
  from exhaust_plume.products.full_regions import dilution_points, exhaust_radii

  flow = _flow()
  local = concentration_regions(flow)
  assert tuple(x.mass_fraction for x in local) == CONCENTRATIONS
  tip = local[-1]
  assert tip.last_arc_m == flow.end_m and tip.summary()['touches_last_section']
  assert max(p['arc_m'] for p in dilution_points(flow)) < tip.last_arc_m
  assert 0 < tip.maximum_diameter_m < 2*exhaust_radii(flow)[:, 0].max() < 2*flow.sections.radius_m.max()
  assert tip.widest_at_m < tip.last_arc_m and 0 < tip.radius_m[-1] < tip.maximum_diameter_m/2
  assert np.any(tip.downstream_mid_radius_m != tip.upstream_mid_radius_m)
  assert not local[0].summary()['touches_last_section']
  with pytest.raises(ValueError):
    tip.radius_m[-1] = 5.
  ####
####


def test_truncated_exit_and_invalid_selections():
  flow = _flow(extent={'max_arc_length_m': 1.e-14})
  assert len(flow.sections.arc_m) == 1
  for region in concentration_regions(flow):
    assert region.maximum_diameter_m == flow.core.source.diameter_m
    assert region.radius_at(0.) == .5*region.maximum_diameter_m
    assert region.volume_m3 == region.last_arc_m == 0.
    for arc in (-1., 1., np.inf, np.nan):
      with pytest.raises(ValueError):
        region.radius_at(arc)
      ####
    ####
  ####
  for bad in ((), (0.,), (-1.,), (1.1,), (np.nan,), (np.inf,), ((.1,),)):
    with pytest.raises(ValueError):
      concentration_regions(flow, bad)
    ####
  ####
####
