"""Pressure force, ordered material transfer and unambiguous gas owners at a moving boundary."""

from __future__ import annotations

from dataclasses import replace
import json
from math import pi
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.plume.full_plume import solve_full_plume
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.models.plume.pressure_transfer import _remap, audit_transfer, transport
from exhaust_plume.products.full_regions import sample_sr, sample_xyz, section_frame


CONFIG = Path(__file__).resolve().parents[4]/'fixtures/products/visual_full_v1.json'


def _case(wind=(0., 0., 0.)):
  raw = json.loads(CONFIG.read_bytes())
  raw['wind_mps'] = list(wind)
  raw['march']['rings'] = 16
  raw['verification_rings'] = []
  return FullPlumeCase.model_validate_json(json.dumps(raw), strict=True)
####


def test_transfer_overlaps_split_a_reference_annulus_in_exhaust_mass_order():
  # Reference mass edges 0, .3, .7, 1. Retain .4 and put the
  # released .6 into two rings carrying .2 and .4 of the exhaust.
  quantities = np.array([[[99., 6.], [1., 3.], [7., 5.]]])
  local, mean = _remap(np.array([[.3, .4, .3]]), np.array([[.6]]),
                       np.array([[1., .5]]), np.array([[.2, .8]]), quantities)
  np.testing.assert_allclose(local[0], [[1., 3.], [5.5, 4.5]])
  np.testing.assert_allclose(mean[0], [4., 4.])
####


@pytest.fixture(scope='module', params=[(0., 0., 0.), (0., 50., 0.), (40., -20., 35.)])
def pair(request):
  base = solve_full_plume(_case(request.param))
  return base, transport(base, 'ordered'), transport(base, 'carried')
####


def test_reconstructs_density_and_preserves_every_annular_flux(pair):
  base, ordered, carried = pair
  s, gas = base.sections, base.case.gas
  ambient = base.case.ambient_gas
  native, source = base.core.sections, base.core.source
  n = len(native.x_m)
  pa = base.case.ambient_pressure_Pa
  assert not carried.core_edges_m.flags.writeable and not carried.layer.pressure_Pa.flags.writeable
  np.testing.assert_array_equal(ordered.core_edges_m, carried.core_edges_m)
  np.testing.assert_array_equal(ordered.layer.pressure_Pa, pa)
  np.testing.assert_array_equal(carried.layer.exhaust_fraction, base.profile.exhaust_fraction)
  assert np.max(carried.layer.pressure_Pa/pa) > 1.01 and np.min(carried.layer.pressure_Pa/pa) < .99
  assert np.any(carried.core_edges_m[1:-1, 1:] == carried.core_edges_m[1:-1, :-1])
  assert any(abs(carried.core_radius_m[:n]-s.core_radius_m[:n]) > 1.e-10)
  np.testing.assert_array_equal(carried.layer.outer_radius_m[n-1:], base.profile.outer_radius_m[n-1:])
  np.testing.assert_array_equal(carried.layer.velocity_mps[n-1:], base.profile.velocity_mps[n-1:])
  core_area = pi*np.diff(carried.core_edges_m**2, axis=1, prepend=0.)
  retained = np.sum(native.density_kgpm3*native.axial_velocity_mps*core_area, axis=1)
  np.testing.assert_allclose(retained, s.core_scale[:n]**2*source.mass_flow_kgps, rtol=1.e-10, atol=1.e-11)

  def fluxes(field):
    layer = field.layer
    r0 = field.core_radius_m[:, None]
    area = pi*np.diff(layer.outer_radius_m**2, axis=1, prepend=r0**2)
    f = layer.exhaust_fraction
    cp = gas.specific_heat_pressure_JpkgK*f+ambient.specific_heat_pressure_JpkgK*(1-f)
    r = gas.specific_gas_constant_JpkgK*f+ambient.specific_gas_constant_JpkgK*(1-f)
    assert np.min(area) >= 0.
    wet = area > 0
    np.testing.assert_allclose((layer.density_kgpm3*r*layer.temperature_K)[wet], layer.pressure_Pa[wet])
    mass = area*layer.density_kgpm3*layer.velocity_mps
    momentum = mass*layer.velocity_mps+area*(layer.pressure_Pa-pa)
    enthalpy = mass*(cp*layer.temperature_K+.5*layer.velocity_mps**2)
    assert field.audit.maximum_error < 1.e-9
    return mass, momentum, enthalpy
  ####

  for a, b in zip(fluxes(ordered), fluxes(carried), strict=True):
    np.testing.assert_allclose(a, b, rtol=1.e-8, atol=1.e-10*np.max(a))
  ####
####


def test_changed_pressure_has_one_state_at_the_core_and_shared_walls(pair):
  base, _, field = pair
  s, q, p = base.sections, field.layer, base.case.ambient_pressure_Pa
  a, _ = section_frame(s, base.case.wind_mps)
  # Probe a real layer with nonambient pressure in an arbitrary tilt.
  k, ring = np.unravel_index(np.argmax(q.pressure_Pa), q.pressure_Pa.shape)
  wall = field.core_radius_m[k]
  assert sample_sr(field, float(s.arc_m[k]), float(wall)).region == 'core'
  assert sample_sr(field, float(s.arc_m[k]), float(wall+1.e-10)).region == 'shear-layer'
  r0 = q.outer_radius_m[k, ring-1] if ring else wall
  point = .5*(r0+q.outer_radius_m[k, ring])
  state = sample_sr(field, float(s.arc_m[k]), point)
  xyz = sample_xyz(field, *(s.center_m[k]+point*a[k]))
  assert xyz.zone_id == state.zone_id
  assert state.station == k and state.ring == ring and state.region == 'shear-layer'
  assert xyz.pressure_Pa == state.pressure_Pa == q.pressure_Pa[k, ring] > p
  assert state.density_kgpm3 == q.density_kgpm3[k, ring]
  assert sample_sr(field, float(s.arc_m[k]), float(field.radius_m[k]+1.e-9)) is None
  # At a vanished ring, sample the still occupied end of the closing interval.
  widths = np.diff(field.core_edges_m, axis=1, prepend=0.)
  i, j = np.argwhere((widths[:-1] > 0.) & (widths[1:] == 0.))[0]
  r = .25*field.core_edges_m[i]+.75*field.core_edges_m[i+1]
  center = .5*(r[j]+(r[j-1] if j else 0.))
  closing = sample_sr(field, float(.25*s.arc_m[i]+.75*s.arc_m[i+1]), center)
  assert closing.station == i and closing.ring == j
####


def test_new_pressure_cannot_be_painted_over_the_old_primitive_states(pair):
  base, _, field = pair
  wrong = replace(field.layer, pressure_Pa=np.full_like(field.layer.pressure_Pa, base.case.ambient_pressure_Pa))
  with pytest.raises(ValueError, match='Invalid pressure transfer'):
    audit_transfer(base, field.core_edges_m, wrong)
  ####
  wrong = replace(field.layer, mach=field.layer.mach*1.01)
  with pytest.raises(ValueError, match='Invalid pressure transfer'):
    audit_transfer(base, field.core_edges_m, wrong)
  ####
  moved = field.core_edges_m.copy()
  moved[1] *= .95
  with pytest.raises(ValueError, match='Unclosed'):
    audit_transfer(base, moved, field.layer)
  ####
####


def test_a_truncated_pressure_run_cannot_enter_the_transfer_comparison():
  truncated = solve_full_plume(_case().with_pressure_budget(1, 4000))
  assert truncated.end_m is None and truncated.shock_end_m is None
  with pytest.raises(ValueError, match='complete resolved train'):
    transport(truncated, 'carried')
  ####
####


def test_unused_concentration_intervals_have_no_area_and_cannot_own_gas():
  from exhaust_plume.models.plume.full_source import AlignedMixing

  profile = AlignedMixing(nodes=12, rim_fraction=.9999, concentration_edges=(.905, .50, .1, .01))
  flow = solve_full_plume(_case().model_copy(update={'profile': profile}))
  for method in ('ordered', 'carried'):
    field = transport(flow, method)
    layer = field.layer
    width = np.diff(layer.outer_radius_m, axis=1, prepend=field.core_radius_m[:, None])
    n = len(field.core_edges_m)
    assert (width >= 0.).all() and field.audit.maximum_error < 1.e-8
    idle = (width == 0.) & (flow.sections.layer_mass_flow_kgps[:, None] > 0.)
    assert idle[1:n].any()
    np.testing.assert_allclose(layer.temperature_K[idle], flow.profile.temperature_K[idle])
    np.testing.assert_allclose(layer.velocity_mps[idle], flow.profile.velocity_mps[idle])
    i, j = np.argwhere(idle[:n])[0]
    state = sample_sr(field, float(flow.sections.arc_m[i]), float(layer.outer_radius_m[i, j]))
    assert state.station == i and state.outer_radius_m > state.inner_radius_m
  ####
####
