"""A forward-only counterflow calculation must never masquerade as final dilution."""

from __future__ import annotations

import json
from math import expm1, log1p, pi, sqrt
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from exhaust_plume.models.plume.counterflow import CounterflowCase, penetration, solve_counterflow, with_counterflow
from exhaust_plume.models.plume.forward_limits import forward_limits, reference_capacity_m
from exhaust_plume.models.plume.full_plume import solve_full_plume, still_air_control
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products import visual_cli
from exhaust_plume.products._visual_full import full_record, sizing_summary
from exhaust_plume.products.full_regions import _chord_bounds, sample_xyz
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_gas import audit_gas
from exhaust_plume.products.plume_inventory import projected_bounds, spatial_inventory, upwind_extents

FIXTURE = Path(__file__).resolve().parents[4]/'fixtures/products/visual_full_v1.json'


def _case():
  base = json.loads(FIXTURE.read_bytes())
  base['march']['rings'] = 16
  base['wind_mps'] = [0., 0., 0.]
  base['verification_rings'] = []
  base['profile']['concentration_edges'] = [.5, .1, .05, .01]
  return FullPlumeCase.model_validate_json(json.dumps(base))
####


@pytest.fixture(scope='module')
def still():
  return solve_full_plume(_case())
####


def test_counterflow_is_opt_in_and_rejects_unmodeled_inlets():
  base = _case()
  with pytest.raises(ValueError, match='Reverse axial'):
    base.with_conditions(coflow_mps=-10.)
  ####
  for speed in (-20., 0., float('nan'), float('inf')):
    with pytest.raises(ValueError, match='positive opposing'):
      CounterflowCase.from_still(base, speed)
    ####
  ####
  opposed = CounterflowCase.from_still(base, 50.)
  assert CounterflowCase.model_validate_json(opposed.model_dump_json()) == opposed
  assert opposed.wind_mps == (-50., 0., 0.)
  with pytest.raises(ValueError, match='solve_counterflow'):
    solve_full_plume(opposed)
  ####
  with pytest.raises(ValueError, match='straight back'):
    CounterflowCase.model_validate(dict(opposed.model_dump(), wind_mps=(-50., 1., 0.)))
  ####
  with pytest.raises(ValueError, match='still air'):
    CounterflowCase.from_still(base.with_conditions(coflow_mps=20.), 50.)
  ####
  for pa in (0., 1.e-6):
    with pytest.raises(ValueError, match='continuum'):
      CounterflowCase.from_still(base.with_conditions(ambient_pressure_Pa=pa), 50.)
    ####
  ####
  with pytest.raises(ValueError, match='No forward interval'):
    solve_counterflow(CounterflowCase.from_still(base, 100., minimum_speed_ratio=20.))
  ####
####


def test_closed_integral_recovers_the_shear_law_and_a_finite_stopping_scale():
  base = _case()
  source = discharge(base)
  j, m = source.impulse_mps, source.mass_flow_kgps
  for u in (.01, 10., 50., 100.):
    case = CounterflowCase.from_still(base, u)
    z = penetration(case, source)
    assert z.zero_impulse_m > z.forward_limit_m > 0.
    assert z.imported_at(z.zero_impulse_m) == z.stall_import
    assert z.stall_import*u == pytest.approx(j)
    assert (j-u*z.forward_import)/(1.+z.forward_import) == pytest.approx(u)
    assert z.imported_at(z.forward_limit_m) == pytest.approx(z.forward_import)
    with pytest.raises(ValueError, match='zero axial'):
      z.distance_m(z.stall_import*1.01)
    ####
    with pytest.raises(ValueError, match='outside'):
      z.imported_at(z.zero_impulse_m*1.01)
    ####
    ta, pa = case.ambient_temperature_K, case.ambient_pressure_Pa
    cp = case.gas.specific_heat_pressure_JpkgK
    cpa = case.ambient_gas.specific_heat_pressure_JpkgK
    ra = case.ambient_gas.specific_gas_constant_JpkgK
    r = case.gas.specific_gas_constant_JpkgK
    mix = case.mixing

    def integrate(q, state):
      ratio = expm1(q)
      v = (j-u*ratio)/(1.+ratio)
      h = source.energy_W/m+ratio*(cpa*ta+.5*u*u)
      temp = (h-.5*(1.+ratio)*v*v)/(cp+ratio*cpa)
      density = pa*(1.+ratio)/((r+ratio*ra)*temp)
      radius = sqrt(m*(1.+ratio)/(pi*density*v))
      alpha = mix.shear_coefficient*(1.-(1.-mix.initial_development)*np.exp(-state[0]/z.development_m))
      imported = 2*pi*radius*sqrt(density*pa/(ra*ta))*alpha*(v+u)
      return [m*(1.+ratio)/imported]
    ####
    points = np.linspace(0., log1p(z.forward_import), 25)
    ref = solve_ivp(integrate, (0., points[-1]), [0.], t_eval=points, rtol=1.e-11, atol=1.e-13, method='DOP853')
    assert ref.success
    np.testing.assert_allclose([z.distance_m(expm1(q)) for q in points], ref.y[0], atol=1.e-9, rtol=2.e-9)
  ####
####


def test_all_forward_disks_conserve_opposing_momentum_energy_and_exhaust(still):
  item = with_counterflow(still, 50.)
  flow, z = item.flow, item.balance
  s, p, e = flow.sections, flow.profile, flow.core.source
  assert flow.core is still.core
  record = full_record(flow)
  speeds = record['counterflow']['speed_boundaries']
  assert speeds['transfer_limit_mps'] == pytest.approx(speeds['all_grids_limit_mps'])
  assert speeds['transfer_limit_mps'] > 50. > speeds['concentrations'][1]['opposing_limit_mps']
  assert 'Opposing speed at forward cut' in sizing_summary(record)
  assert flow.stop == 'counterflow-speed-limit' and flow.end_m is None
  assert flow.completed_cells == len(flow.core.cells) > 2 and flow.shock_end_m is not None
  assert item.retained_m == pytest.approx(z.forward_limit_m)
  assert s.entrained_kgps[-1] == pytest.approx(e.mass_flow_kgps*z.forward_import)
  assert s.layer_velocity_mps[-1] == pytest.approx(50.)
  assert p is not None and s.core_radius_m[-1] == 0.
  assert np.all(s.tangent[:, 0] == 1.)
  assert np.all(p.velocity_mps[np.diff(p.outer_radius_m, axis=1, prepend=s.core_radius_m[:, None]) > 0] > 0.)
  assert flow.audit.maximum_error < 1.e-10 and audit_gas(flow)['relative_total_enthalpy'] < 1.e-10
  area = pi*np.diff(p.outer_radius_m[-1]**2, prepend=0.)
  impulse = np.sum(area*p.density_kgpm3[-1]*p.velocity_mps[-1]**2)
  assert impulse == pytest.approx(e.thrust_N-50.*s.entrained_kgps[-1], rel=1.e-10)
  cells = cell_balances(flow)
  assert len(cells) == len(flow.core.cells)
  assert all(a['outlet'] is b['inlet'] for a, b in zip(cells[:-1], cells[1:], strict=True))
  hit = sample_xyz(flow, item.retained_m, .25*s.radius_m[-1], 0.)
  assert hit is not None and hit.arc_m == pytest.approx(item.retained_m)
  assert sample_xyz(flow, z.zero_impulse_m, 0., 0.) is None
  assert len(spatial_inventory(flow, include_gas=True).regions) > len(cells)
####


def test_speed_and_drawing_limits_cannot_invent_decay_or_a_return_flow(still):
  result = with_counterflow(still, 150.)
  p = result.flow
  assert p.end_m is None and p.shock_end_m is None
  assert result.retained_m <= result.balance.forward_limit_m
  assert 0 < p.completed_cells < len(still.core.cells)
  assert len(cell_balances(p)) == p.completed_cells
  assert any(r['part'] == 'remainder' for r in spatial_inventory(p).regions)
  assert p.audit.maximum_error < 1.e-10
  earlier = with_counterflow(still, 150., minimum_speed_ratio=2.)
  assert earlier.retained_m < result.retained_m
  assert earlier.balance.zero_impulse_m == result.balance.zero_impulse_m
  assert earlier.flow.completed_cells <= p.completed_cells
  assert with_counterflow(still, .1).flow.stop == 'counterflow-comparison-limit'
  settings = CounterflowCase.from_still(still.case, 50.).model_dump()
  settings['extent']['max_arc_length_m'] = 1.
  truncated = solve_counterflow(CounterflowCase.model_validate(settings))
  assert 0. < truncated.retained_m <= 1.
  assert truncated.flow.stop == 'spatial-domain-limit'
  assert truncated.flow.end_m is None and truncated.flow.shock_end_m is None
####


def test_native_counterflow_exports_replay_and_keep_censored_trials_separate(tmp_path):
  config = _case()
  raw = config.model_dump()
  raw['verification_rings'] = (12,)
  raw['extent']['max_arc_length_m'] = 2.
  original = FullPlumeCase.model_validate(raw)
  input_path = tmp_path/'start.json'
  input_path.write_text(original.model_dump_json(), encoding='utf-8')
  target = tmp_path/'opposed'
  assert visual_cli.main([
    '--full', '--config', str(input_path), '--output-dir', str(target), '--counterflow', '50',
    '--compare-still', '--channel', 'temperature', '--split-regions', '--ring-segments', '12',
  ]) == 0
  record = json.loads((target/'visual_full.json').read_bytes())
  assert record['config']['wind_mps'] == [-50., 0., 0.]
  assert record['counterflow']['forward_only'] and record['counterflow']['censored_pressure_trials'] == 2
  assert all(g['coupled_candidate_m'] is None and g['beyond_forward_limit'] for g in record['radial_checks'])
  assert record['shock_end_m'] is record['plume_end_m'] is record['decay_range'] is None
  assert 'speed_boundaries' not in record['counterflow']
  assert record['counterflow']['zero_impulse_m'] > record['counterflow']['forward_limit_m'] > 2.
  still = json.loads((target/'visual_still.json').read_bytes())
  assert still['config']['wind_mps'] == [0., 0., 0.] and 'counterflow' not in still
  for path in ('visual_full.glb', 'visual_full_parts.glb', 'visual_still.glb', 'visual_still_parts_cutaway.glb'):
    assert (target/path).read_bytes()[:4] == b'glTF'
  ####
  for name in ('visual_full', 'visual_still'):
    page = (target/f'{name}_parts.html').read_text(encoding='utf-8')
    assert f'href="{name}.html"' in page
    assert f"'{name}_parts'" in page
  ####
  assert 'Forward gas only' in (target/'visual_pair.html').read_text(encoding='utf-8')
  replay = tmp_path/'rerun'
  input_path.write_text(json.dumps(record['config']), encoding='utf-8')
  assert visual_cli.main(['--full', '--config', str(input_path), '--output-dir', str(replay), '--ring-segments', '12']) == 0
  restored = json.loads((replay/'visual_full.json').read_bytes())
  for key in ('config', 'counterflow', 'radial_checks', 'source_digest_sha256', 'audit', 'retained'):
    assert restored[key] == record[key]
  ####
####

def test_oblique_wind_preserves_vector_impulse_and_rotates_every_disk(still):
  first = with_counterflow(still, 25., crosswind_mps=(30., 40.))
  second = with_counterflow(still, 25., crosswind_mps=(-40., 30.))
  a, b = first.flow.sections, second.flow.sections
  assert first.balance.zero_impulse_m is None and first.retained_m == pytest.approx(first.balance.forward_limit_m)
  assert first.flow.core is second.flow.core is still.core and first.flow.end_m is None
  assert first.flow.stop == second.flow.stop == 'counterflow-speed-limit'
  assert first.flow.case.still_case() == still.case
  control = still_air_control(first.flow)
  assert control.case == still.case and control.core is still.core
  assert np.array_equal(control.sections.center_m, still.sections.center_m)
  assert first.flow.case.wind_mps == (-25., 30., 40.)
  np.testing.assert_allclose(a.radius_m, b.radius_m, atol=1.e-11, rtol=1.e-11)
  for p, q in ((a.tangent, b.tangent), (a.center_m, b.center_m)):
    np.testing.assert_allclose(p[:, 0], q[:, 0])
    np.testing.assert_allclose(p[:, 1], q[:, 2])
    np.testing.assert_allclose(p[:, 2], -q[:, 1])
  ####
  profile = first.flow.profile
  assert profile is not None and a.core_radius_m[-1] == 0.
  area = pi*np.diff(profile.outer_radius_m[-1]**2, prepend=0.)
  thrust = np.sum(area*profile.density_kgpm3[-1]*profile.velocity_mps[-1]**2)
  total = thrust*a.tangent[-1]-a.entrained_kgps[-1]*np.array(first.flow.case.wind_mps)
  np.testing.assert_allclose(total, (still.core.source.thrust_N, 0., 0.), atol=1.e-8)
  assert a.layer_velocity_mps[-1]*a.tangent[-1, 0] == pytest.approx(25.)
  assert min(abs(a.tangent @ np.asarray(first.flow.case.wind_mps))) < 1.e-8
  assert first.flow.audit.maximum_error < 1.e-10
  assert audit_gas(first.flow)['relative_total_enthalpy'] < 1.e-10
  for k in np.linspace(0, len(a.arc_m)-1, 12, dtype=int):
    rim = a.radius_m[k]*np.array([0., .8, -.6])
    point = sample_xyz(first.flow, *(a.center_m[k]+.7*rim))
    assert point is not None and point.arc_m == pytest.approx(a.arc_m[k])
    assert sample_xyz(first.flow, *(a.center_m[k]+1.01*rim)) is None
  ####
####


def test_oblique_return_and_intersecting_disks_are_withheld(still):
  tilted = with_counterflow(still, 50., crosswind_mps=(50., 0.))
  f, s = tilted.flow, tilted.flow.sections
  assert f.stop == 'counterflow-section-limit' and tilted.retained_m < tilted.balance.forward_limit_m
  assert f.audit.maximum_turn_radius_ratio < 1. and f.audit.maximum_error < 1.e-10
  assert s.layer_velocity_mps[-1]*s.tangent[-1, 0] > 50.
  assert f.end_m is None and tilted.balance.zero_impulse_m is None
  assert sample_xyz(f, *(s.center_m[-1]+.01*s.tangent[-1])) is None
  assert len(cell_balances(f)) == f.completed_cells
  assert all(b <= len(s.arc_m)-1 for b in (c.end_station for c in f.core.cells[:f.completed_cells]))
  fast = with_counterflow(still, 150., crosswind_mps=(50., 0.))
  assert fast.flow.completed_cells < len(still.core.cells)
  assert fast.flow.end_m is None and fast.flow.shock_end_m is None
  assert any(r['part'] == 'remainder' for r in spatial_inventory(fast.flow).regions)
  assert fast.flow.audit.maximum_error < 1.e-10
  oblique = CounterflowCase.from_still(still.case, 50., crosswind_mps=(30., 40.))
  with pytest.raises(ValueError, match='forward-only'):
    penetration(oblique, still.core.source)
  ####
  raw = oblique.model_dump()
  raw['mixing']['crossflow_coefficient'] = 0.
  with pytest.raises(ValueError, match='transverse'):
    CounterflowCase.model_validate(raw)
  ####
  raw = oblique.model_dump()
  raw['extent']['max_arc_length_m'] = 2.
  part = solve_counterflow(CounterflowCase.model_validate(raw))
  assert part.flow.stop == 'spatial-domain-limit' and 0. < part.retained_m <= 2.
  assert part.flow.shock_end_m is None
####


def test_tiny_transverse_component_recovers_the_analytic_opposing_limit(still):
  for speed in (25., 50., 150.):
    axial = with_counterflow(still, speed)
    tilted = with_counterflow(still, speed, crosswind_mps=(1.e-7, 0.))
    assert tilted.flow.completed_cells == axial.flow.completed_cells
    assert tilted.balance.forward_limit_m == pytest.approx(axial.balance.forward_limit_m, rel=1.e-8)
    for column in ('arc_m', 'radius_m', 'entrained_kgps'):
      np.testing.assert_allclose(getattr(tilted.flow.sections, column), getattr(axial.flow.sections, column),
                                 atol=1.e-8, rtol=1.e-7)
    ####
  ####
####


def test_cli_signed_vector_round_trip_preserves_the_early_stop(tmp_path):
  src = tmp_path/'source.json'
  src.write_text(_case().model_dump_json(), encoding='utf-8')
  records = []
  for folder, opts in [('start', ['--counterflow', '50', '--crosswind', '30', '40', '--compare-still']), ('again', [])]:
    out = tmp_path/folder
    assert visual_cli.main(['--full', '--config', str(src), '--output-dir', str(out), '--ring-segments', '12', *opts]) == 0
    r = json.loads((out/'visual_full.json').read_bytes())
    expected = CounterflowCase.from_still(_case(), 50., crosswind_mps=(30., 40.))
    assert r['config'] == expected.model_dump(mode='json')
    if folder == 'start':
      reference = json.loads((out/'visual_still.json').read_bytes())
      assert reference['config'] == _case().model_dump(mode='json')
    ####
    assert r['plume_end_m'] is None and r['counterflow']['zero_impulse_m'] is None
    assert r['counterflow']['section_limited'] and r['counterflow']['last_mean_mps'] > 50.
    assert r['counterflow']['transverse_mps'] == 50.
    summary = sizing_summary(r)
    assert 'A + marks a contour' in summary and 'Contour reach into the air' in summary
    for p in r['concentration_regions']:
      if p['volume_m3'] > 0.:
        label = f">={100*p['mass_fraction']:g}%"
        assert label in summary and (label+'+' in summary) == p['touches_last_section']
      ####
    ####
    records.append(r)
    src.write_text(json.dumps(r['config']), encoding='utf-8')
  ####
  for key in ('config', 'source_digest_sha256', 'counterflow', 'audit', 'retained'):
    assert records[0][key] == records[1][key]
  ####
####


def test_oblique_projection_includes_the_sides_and_midpoint_jumps(still):
  a = with_counterflow(still, 50., crosswind_mps=(30., 40.)).flow
  b = with_counterflow(still, 50., crosswind_mps=(-40., 30.)).flow
  cuts = concentration_regions(a)
  x = upwind_extents(a, cuts)
  y = upwind_extents(b, concentration_regions(b))
  assert x['upwind_edge_m'] == pytest.approx(y['upwind_edge_m'], rel=1.e-8)
  assert x['upwind_center_m'] < x['upwind_edge_m']
  assert x['upwind_center_m'] == pytest.approx(y['upwind_center_m'], rel=1.e-8)
  axis = np.array(x['upwind_direction'])
  s = a.sections
  assert np.linalg.norm(axis) == pytest.approx(1.)
  for r, observed in zip(cuts, x['upwind_contours'], strict=True):
    low, high = projected_bounds(a, (50., -30., -40.), r)
    assert high == observed['upwind_edge_m']
    assert projected_bounds(a, (-5., 3., 4.), r) == pytest.approx((-high, -low), abs=1.e-7)
    for f in (0., .25, .5, .75, 1.):
      c = (1.-f)*s.center_m[:-1]+f*s.center_m[1:]
      normal = (1.-f)*s.tangent[:-1]+f*s.tangent[1:]
      factor = np.linalg.norm(np.cross(normal, axis), axis=1)/np.linalg.norm(normal, axis=1)
      if f == .5:
        radius = np.maximum(r.upstream_mid_radius_m, r.downstream_mid_radius_m)
      elif f < .5:
        radius = (1.-2.*f)*r.radius_m[:-1]+2.*f*r.upstream_mid_radius_m
      else:
        radius = (2.-2.*f)*r.downstream_mid_radius_m+(2.*f-1.)*r.radius_m[1:]
      ####
      occupied = radius > 0.
      assert np.all((c@axis+radius*factor)[occupied] <= high+1.e-10)
      assert np.all((c@axis-radius*factor)[occupied] >= low-1.e-10)
    ####
  ####
  with pytest.raises(ValueError, match='opposing'):
    upwind_extents(still, concentration_regions(still))
  ####
  with pytest.raises(ValueError, match='projection'):
    projected_bounds(a, (0., 0., 0.))
  ####
  with pytest.raises(ValueError, match='arc grid'):
    projected_bounds(still, (1., 0., 0.), cuts[0])
  ####
####


def test_bound_includes_a_disk_perpendicular_to_the_projection_inside_a_chord():
  # Endpoint projections are at most 0.8. The interpolated normal crosses zero in x
  # away from the midpoint. The swept support reaches 1 inside the chord.
  a = np.array([[0., 0., 0., 1., -.6, .8, 0.]])
  b = np.array([[0., 2., 0., 1., .8, .6, 0.]])
  lo, hi = _chord_bounds(a, b)
  assert 1. <= hi[0] <= 1.+1.e-8 and -1.-1.e-8 <= lo[0] <= -1.
####


def test_axial_extent_traces_the_last_occupied_half_chord(still):
  jet = with_counterflow(still, 10.).flow
  cuts = concentration_regions(jet)
  x = upwind_extents(jet, cuts)
  assert x['upwind_center_at_cut']
  assert x['upwind_center_m'] == x['upwind_edge_m'] == jet.sections.arc_m[-1]
  for c, measured in zip(cuts, x['upwind_contours'], strict=True):
    assert measured['upwind_edge_m'] == c.last_arc_m
    assert projected_bounds(jet, (1., 0., 0.), c) == pytest.approx((0., c.last_arc_m))
  ####
####


def test_cut_speeds_predict_pressure_and_peak_contact_using_separate_integrals(still):
  length = float(still.core.x_m[-1])
  source = still.core.source
  assert length > still.shock_end_m > 0.
  for ratio in (1., 2.):
    limit = forward_limits(still.case, length, minimum_speed_ratio=ratio)
    assert limit.transfer_mps > limit.concentration_mps(.1) > limit.concentration_mps(.05) > 0.
    for factor in (.9999, 1.0001):
      cut = with_counterflow(still, factor*limit.transfer_mps, minimum_speed_ratio=ratio).flow
      assert (cut.shock_end_m is None) == (factor > 1.)
      plume = with_counterflow(still, factor*limit.concentration_mps(.1), minimum_speed_ratio=ratio).flow
      selected, = concentration_regions(plume, (.1,))
      assert bool(selected.radius_m[-1] > 0.) == (factor > 1.)
    ####
    case = CounterflowCase.from_still(still.case, limit.transfer_mps, minimum_speed_ratio=ratio)
    capacity = reference_capacity_m(penetration(case, source), case.mixing.core_radius_exponent)
    assert capacity == pytest.approx(length, rel=1.e-9)
    peak = CounterflowCase.from_still(still.case, limit.concentration_mps(.1), minimum_speed_ratio=ratio)
    b = penetration(peak, source).forward_import
    assert 2./((1.+b)*(1.+limit.rim_fraction)) == pytest.approx(.1)
  ####
####


@pytest.mark.parametrize('exponent', [.4, 1., 2.])
def test_pressure_capacity_falls_with_opposing_speed_in_each_development_model(exponent):
  base = _case()
  for start in (.1, 1.):
    params = base.mixing.model_copy(update={'initial_development': start, 'core_radius_exponent': exponent})
    cfg = base.model_copy(update={'mixing': params})
    source = discharge(cfg)
    j = source.impulse_mps
    caps = [reference_capacity_m(penetration(CounterflowCase.from_still(cfg, u*j), source), exponent)
            for u in np.geomspace(.001, .95, 15)]
    assert np.all(np.diff(caps) < 0.)
    assert forward_limits(cfg, caps[-1]).transfer_mps == pytest.approx(j*.95)
    assert forward_limits(cfg, caps[0]).concentration_mps(.1) == pytest.approx(j*.001)
    assert forward_limits(cfg, 0.).transfer_mps == pytest.approx(j)
  ####
####


def test_speed_comparison_excludes_crossflow_drawing_clips_and_unspecified_levels():
  base = _case()
  for length in (-1., np.nan, np.inf):
    with pytest.raises(ValueError, match='nonnegative'):
      forward_limits(base, length)
    ####
  ####
  for ratio in (.5, np.inf):
    with pytest.raises(ValueError, match='speed ratio'):
      forward_limits(base, 1., minimum_speed_ratio=ratio)
    ####
  ####
  for changes in (dict(wind_mps=(0., 1., 0.)), dict(extent=base.extent.model_copy(update={'max_arc_length_m': 1.})),
                  dict(profile=None)):
    with pytest.raises(ValueError, match='still air'):
      forward_limits(base.model_copy(update=changes), 1.)
    ####
  ####
  limit = forward_limits(base, 1.)
  for fraction in (.001, 1., np.nan):
    with pytest.raises(ValueError, match='level'):
      limit.concentration_mps(fraction)
    ####
  ####
####
