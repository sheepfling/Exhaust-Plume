"""Conditional transonic pocket between a supersonic nozzle and the continuing annular train."""

from __future__ import annotations

from math import pi
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.nozzle import NozzleExitState
from exhaust_plume.models.plume.full_core import _grid
from exhaust_plume.models.plume.full_plume import _couple, solve_full_plume
from exhaust_plume.models.plume.full_source import FullPlumeCase, PressureTrial, design_exit
from exhaust_plume.models.shock_train import mixed as m
from exhaust_plume.models.shock_train.annular import AnnularStop, audit_annular_fluxes, solve_annular_train
from exhaust_plume.products._visual_full import full_preview, full_record, sizing_summary
from exhaust_plume.products.full_regions import sample_sr
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_gas import audit_gas


def _case(rings=12, pressure_ratio=.677, area_ratio=1.2750217, *, family='round', handoff=1., **opts):
  """The round control is close to the THX5 overexpanded design Mach 1.63."""
  base = Path(__file__).resolve().parents[4]/'fixtures/products/visual_full_v1.json'
  c = FullPlumeCase.model_validate_json(base.read_bytes()).with_nozzle(family=family, area_ratio=area_ratio)
  c = c.model_copy(update={'verification_rings': (), 'march': c.march.model_copy(update={'rings': rings})})
  c = c.with_conditions(ambient_pressure_Pa=design_exit(c).static_pressure_Pa/pressure_ratio)
  spec = c.with_mixed_start(handoff).model_dump()
  spec['march'].update(opts)
  return FullPlumeCase.model_validate(spec)
####


def _exit(c):
  e = design_exit(c)
  assert isinstance(e, NozzleExitState)
  return e
####


def test_contact_flux_in_moving_frame_and_both_upwind_limits():
  left = np.array([1., 2., .75, .8])[:, None]
  right = np.array([.5, 1., .5, .8])[:, None]
  # v - .25 u = .25 on both sides of a moving density and shear jump.
  f = m._transverse(left, right, .25, .25, 1.4)
  np.testing.assert_allclose(f[:, 0], [0., -.2, .8], atol=1.e-14)
  for speed, state in ((5., right), (-5., left)):
    moving = m._transverse(left, right, .25, speed, 1.4)
    rho, u, v, p = state[:, 0]
    mass = rho*(v-.25*u-speed)
    np.testing.assert_allclose(moving[:, 0], (mass, mass*u-.25*p, mass*v+p))
  ####
####


def test_stationary_normal_shock_and_transonic_rarefaction():
  # Mach two normal shock at gamma 1.4 with unchanged tangential speed.
  g = 1.4
  left = np.array([1., 2., .1, 1./g])[:, None]
  right = np.array([8./3., .75, .1, 4.5/g])[:, None]
  h = 1./(g-1.)+.5*(2.**2+.1**2)
  face = m._trace(m._axial_face(left, right, g), g, h)
  for w in (left, right, face):
    rho, u, v, p = w[:, 0]
    assert (rho*u, rho*u*u+p, rho*u*v) == pytest.approx((2., 4.+1./g, .2))
    assert g*p/(rho*(g-1.))+.5*(u*u+v*v) == pytest.approx(h)
  ####
  # Along this expansion the local sound speed falls from 1 to .7.
  # Its left-running characteristic is stationary at a = u = 11/12.
  left = np.array([1., .5, 0., 1./g])[:, None]
  right = np.array([.7**5, 2., 0., .7**7/g])[:, None]
  raw = m._axial_face(left, right, g)
  np.testing.assert_allclose(raw[:, 0], [(11/12)**5, 11/12, 0., (11/12)**7/g], rtol=1.e-11)
  physical = m._trace(raw, g, 2.625)
  rho, u, v, p = physical[:, 0]
  assert u**2 == pytest.approx(g*p/rho)
  assert g*p/(rho*(g-1.))+.5*(u*u+v*v) == pytest.approx(2.625)
  assert (rho*u*u, p) == pytest.approx((raw[0, 0]*raw[1, 0]**2, raw[3, 0]))
####


def test_constant_field_is_stationary_on_a_cylinder():
  grid = m._Domain(1.6, 1.4, 1., m.MixedStart(rings=8, mixed_handoff_diameters=1., radial_relaxation=.25))
  rhs, growth, dt, faces, areas = grid.residual(grid.q, grid.area)
  np.testing.assert_allclose(rhs, 0., atol=1.e-13)
  np.testing.assert_allclose(growth, 0., atol=1.e-13)
  assert np.min(dt) > 0.
  np.testing.assert_allclose(faces, np.broadcast_to(grid.inlet[:, :, None], faces.shape))
  np.testing.assert_allclose(areas, 1.)
####


@pytest.fixture(scope='module')
def pocket():
  c = _case().with_concentration_edges((.01, .1, .5))
  return solve_full_plume(c)
####


def test_cross_a_sonic_pocket_then_monitor_the_first_two_weak_cycles(pocket):
  c, core = pocket.case, pocket.core
  e = _exit(c)
  ref = m.AnnularSettings(rings=c.march.rings, radial_relaxation=c.march.radial_relaxation)
  control = solve_annular_train(e, c.ambient_pressure_Pa, ref)
  assert control.stop == AnnularStop.SONIC
  assert not control.cells and _grid(control).mixed is None and 'mixed' not in _grid(control).report()
  assert core.route == 'train' and core.stop == AnnularStop.DECAY.value
  grid, = core.grids
  audit = grid.mixed
  assert audit and 0. < grid.minimum_axial_mach < .9 and audit.subsonic_stations > 0
  assert audit.minimum_outgoing_axial_mach > 1.001
  assert audit.maximum_flux_error < 1.e-8 and audit.maximum_local_enthalpy_deviation < 1.e-12
  assert audit.stationary_residual <= 1.e-8 and audit.maximum_local_stagnation_excess < 1.e-6
  assert audit.maximum_mean_stagnation_change <= 0.
  assert audit.buffer_end_m > audit.handoff_m == pytest.approx(2.*e.radius_m)
  s = core.sections
  assert s is not None and np.all(np.diff(s.x_m) > 0.)
  i, = np.flatnonzero(s.x_m == audit.handoff_m)
  assert i == 2*c.march.rings and s.x_m[i+1] < audit.buffer_end_m
  assert np.min(s.axial_velocity_mps[i:]/np.sqrt(1.4*s.static_pressure_Pa[i:]/s.density_kgpm3[i:])) > 1.001
  flux = audit_annular_fluxes(s, e, c.ambient_pressure_Pa)
  assert max(flux.max_relative_errors) < 1.e-8
  for field in vars(s).values():
    assert not field.flags.writeable
  ####
  assert len(core.cells) > 5 and core.cells[0].start_station == 0
  assert core.cells[-1].end_station == len(s.x_m)-1
  assert [v.weak_count for v in core.cells[-3:]] == [0, 1, 2]
  for cell in core.cells:
    pressure = s.static_pressure_Pa[cell.start_station:cell.end_station+1]
    assert cell.peak_departure_ratio == pytest.approx(np.max(abs(pressure/c.ambient_pressure_Pa-1.)))
    assert cell.outlet_total_pressure_Pa <= cell.inlet_total_pressure_Pa
  ####
  for left, right in zip(core.cells, core.cells[1:]):
    assert left.end_station == right.start_station and left.outlet_total_pressure_Pa == right.inlet_total_pressure_Pa
  ####
  assert core.fade_start_m == core.cells[-2].start_x_m
####

def test_pocket_ownership_local_energy_and_coupled_balances_in_both_winds(pocket):
  still = _couple(pocket.case.with_conditions(crosswind_mps=(0., 0.)), pocket.core)
  assert still.shock_end_m > pocket.shock_end_m > 0.
  for flow in (still, pocket):
    assert flow.end_m > flow.shock_end_m
    assert flow.audit.maximum_error <= 1.e-8
    audit = audit_gas(flow)
    assert audit.pop('occupied_states') > 100
    assert max(audit.values()) < 1.e-10
    cells = cell_balances(flow)
    assert len(cells) == len(flow.core.cells)
    assert max(v for row in cells for k, v in row.items() if k.startswith('relative_')) < 1.e-8
    for a, b in zip(cells, cells[1:]):
      assert a['outlet'] is b['inlet']
      state = sample_sr(flow, b['inlet']['arc_m'], 0.)
      assert state and state.cell == b['cell']
    ####
    s = flow.sections
    core = flow.core.sections
    for i in (8, 2*flow.case.march.rings, 2*flow.case.march.rings+1):
      for j, r in enumerate(core.outer_radius_m[i]*s.core_scale[i]):
        zone = sample_sr(flow, s.arc_m[i], r)
        assert zone and zone.station == i and zone.ring == j
        assert zone.pressure_Pa == core.static_pressure_Pa[i, j]
      ####
    ####
  ####
  report = full_record(pocket)
  assert report['radial_checks'][0]['mixed']['subsonic_stations'] > 0
  assert 'subsonic pocket' in sizing_summary(report)
  assert 'radial' in full_preview(pocket)
####


def test_handoff_after_a_completed_cycle_and_strict_budget_inside_the_pocket():
  c = _case(handoff=2.)
  e = _exit(c)
  assert isinstance(c.march, m.MixedStart)
  inlet = m._inlet(e, c.ambient_pressure_Pa, c.march)
  s = inlet.sections
  train = m._continue(e, c.ambient_pressure_Pa, c.march, s)
  assert train.stop == AnnularStop.DECAY and len(train.cells) > 4
  assert train.cells[0].end_station < len(s.x_m)-1
  np.testing.assert_array_equal(train.sections.x_m[:len(s.x_m)], s.x_m)
  np.testing.assert_array_equal(train.sections.static_pressure_Pa[:len(s.x_m)], s.static_pressure_Pa)
  for updates, reason in (({'max_cells': 1}, AnnularStop.CELLS), ({'max_steps': 4}, AnnularStop.STEPS),
                          ({'max_axial_distance_m': float(s.x_m[5])}, AnnularStop.DOMAIN),
                          ({'max_steps': len(s.x_m)}, AnnularStop.STEPS)):
    options = c.march.model_copy(update=updates)
    short = m._continue(e, c.ambient_pressure_Pa, options, s)
    assert short.stop == reason and short.shock_train_end_x_m is None
    assert short.cells == train.cells[:len(short.cells)]
    np.testing.assert_array_equal(short.sections.x_m, train.sections.x_m[:len(short.sections.x_m)])
  ####
####


def test_projected_lip_shares_one_wind_independent_grid_and_preserves_area():
  c = _case(8, 1., 4., family='cone', handoff=.75)
  trial = PressureTrial(rings=8, step_divisor=2, budget_multiplier=2)
  c = c.model_copy(update={'verification_rings': (trial,)})
  assert c == FullPlumeCase.model_validate_json(c.model_dump_json())
  assert c.with_mixed_start(.75) is c
  changed = c.with_pressure_grids(16, 8, 12)
  assert changed.march.rings == 16 and isinstance(changed.march, m.MixedStart)
  assert changed.verification_rings == (8, 12)
  assert changed.with_pressure_grids(16, 8, 12) is changed
  with pytest.raises(ValueError):
    c.with_pressure_grids(16, 16)
  ####
  with pytest.raises(ValueError):
    c.with_pressure_grids()
  ####
  adjusted = trial.settings(c.march)
  assert isinstance(adjusted, m.MixedStart) and adjusted.axial_refinement == 2.
  assert adjusted.cfl*2. == c.march.cfl
  flow = solve_full_plume(c)
  a, b = flow.core.grids
  assert a.mixed and b.mixed and a.mixed.axial_columns*2 == b.mixed.axial_columns
  assert b.step_divisor == 2 and flow.core.route == 'train'
  s = flow.core.sections
  assert s is not None and s.radial_velocity_mps[0, -1] > 0.
  assert pi*s.outer_radius_m[0, -1]**2 == pytest.approx(c.geometry.exit_area_m2)
  audit = audit_annular_fluxes(s, _exit(c), c.ambient_pressure_Pa, exit_lip_slope=c.lip_slope)
  assert max(audit.max_relative_errors) < 1.e-8
  assert full_record(flow)['decay_range']['earliest_m'] > 0.
####


def test_contact_oscillation_can_settle_without_changing_any_steady_flux():
  # A 25:1 cone at 20 km. The pressure wave reflects near the edge
  # after the handoff. The outlet buffer must settle too.
  c = _case(16, .718, 25., family='cone', handoff=5., buffer_diameters=2.5,
            axial_refinement=.2, max_iterations=3500).with_conditions(altitude_km=20.)
  assert isinstance(c.march, m.MixedStart)
  e = _exit(c)
  options = c.march.model_copy(update={'accelerate': False, 'max_iterations': 2000})
  with pytest.raises(ValueError, match='iteration limit'):
    m._inlet(e, c.ambient_pressure_Pa, options, c.lip_slope)
  ####
  train, report = m.solve_mixed_train(e, c.ambient_pressure_Pa, c.march, exit_lip_slope=c.lip_slope)
  assert train.stop == AnnularStop.DECAY and train.cells[-1].weak_count == 2
  assert report.maximum_flux_error < 1.e-8 and report.stationary_residual <= 1.e-8
  assert report.maximum_local_enthalpy_deviation < 1.e-12
  assert report.minimum_outgoing_axial_mach > 1.001
  assert all(cell.outlet_total_pressure_Pa <= cell.inlet_total_pressure_Pa for cell in train.cells)
####


def test_unconfirmed_outlet_and_incompatible_launches_fail_closed(pocket):
  c = pocket.case
  with pytest.raises(ValueError, match='supersonic handoff'):
    solve_full_plume(c.with_mixed_start(.25))
  ####
  with pytest.raises(ValueError, match='iteration limit'):
    solve_full_plume(_case(max_iterations=1))
  ####
  with pytest.raises(ValueError, match='continuum'):
    c.with_conditions(ambient_pressure_Pa=.001)
  ####
  with pytest.raises(ValueError, match='supersonic nozzle'):
    c.with_nozzle(area_ratio=1.)
  ####
  with pytest.raises(ValueError, match='pressure-matched'):
    solve_full_plume(_case(pressure_ratio=1.))
  ####
  with pytest.raises(ValueError, match='supersonic discharge'):
    solve_full_plume(c.with_conditions(ambient_pressure_Pa=1.99e6))
  ####
  close = _case(8, 1.2, 4., max_steps=4)
  partial = solve_full_plume(close)
  assert partial.core.route == 'partial' and partial.shock_end_m is None and partial.end_m is None
  assert len(partial.sections.arc_m) == 5
####

@pytest.mark.parametrize('area', [4., 1.])
def test_mixed_export_includes_one_gas_state_and_conditional_mesh_metadata(tmp_path, area):
  import json
  from struct import unpack_from

  from exhaust_plume.products import visual_cli

  trial = _case(8, 1.2, area)
  original = trial.model_copy(update={'march': m.AnnularSettings(rings=8, radial_relaxation=.25)})
  config = tmp_path/'input.json'
  config.write_text(original.model_dump_json(), encoding='utf-8')
  out = tmp_path/'out'
  args = ['--config', str(config), '--output-dir', str(out), '--mixed-start', '1', '.5', '--pressure-grids', '8', '10']
  with pytest.raises(SystemExit):
    visual_cli.main(['--train', *args])
  ####
  assert visual_cli.main(['--full', *args, '--ring-segments', '12', '--sample-sr', '.05', '0',
                          '--summary', '--split-regions', '--channel', 'pressure']) == 0
  record = json.loads((out/'visual_full.json').read_bytes())
  assert [item['rings'] for item in record['radial_checks']] == [8, 10]
  assert record['route'] == 'train' and record['sample']['zone']['region'] == 'core'
  assert record['radial_checks'][0]['mixed']['handoff_m'] == pytest.approx(2.*original.geometry.exit_radius_m)
  assert any('subsonic pocket' in note for note in record['claim_limits'])
  for suffix in ('', '_cutaway', '_parts', '_parts_cutaway'):
    data = (out/f'visual_full{suffix}.glb').read_bytes()
    size, = unpack_from('<I', data, 12)
    gltf = json.loads(data[20:20+size])
    assert all(mesh['extras'].get('sonic_inlet', False) == (area == 1.) for mesh in gltf['meshes'])
    assert all(mesh['extras']['mixed_handoff_diameters'] == 1. for mesh in gltf['meshes'])
    assert all(not mesh['extras']['production_claim_allowed'] for mesh in gltf['meshes'])
  ####
  assert 'pocketGrid' in (out/'visual_full.html').read_text(encoding='utf-8')
  assert 'subsonic pocket' in (out/'visual_full_parts.html').read_text(encoding='utf-8')
####


def test_direct_sonic_face_conserves_the_nozzle_state_and_reaches_decay_in_both_winds():
  case = _case(8, 1.5, 1.).with_pressure_grids(8, 10)
  assert isinstance(case.march, m.SonicFaceStart)
  assert FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True) == case
  assert 'sonic_log_density_drop' not in case.march.model_dump()
  e = design_exit(case)
  assert isinstance(e, m.SonicExit)
  wind = solve_full_plume(case)
  core = wind.core
  assert core.route == 'train' and core.stop == AnnularStop.DECAY.value and len(core.cells) > 2
  s = core.sections
  assert s is not None and s.x_m[0] == 0. and s.outer_radius_m[0, -1] == e.radius_m
  for name in ('static_pressure_Pa', 'density_kgpm3', 'static_temperature_K', 'axial_velocity_mps', 'mach'):
    np.testing.assert_allclose(getattr(s, name)[0], getattr(e, name), rtol=1.e-13)
  ####
  assert not np.any(s.radial_velocity_mps[0])
  assert [grid.rings for grid in core.grids] == [8, 10]
  for grid in core.grids:
    assert grid.sonic is None and grid.mixed is not None and grid.mixed.minimum_outgoing_axial_mach > 1.001
    assert grid.maximum_flux_error < 1.e-8
  ####
  check = core.grids[0].mixed
  assert check is not None
  cut, = np.flatnonzero(s.x_m == check.handoff_m)
  assert cut == 16 and s.x_m[cut+1] < check.buffer_end_m
  axial = s.axial_velocity_mps/np.sqrt(case.gas.gamma*s.static_pressure_Pa/s.density_kgpm3)
  assert (axial[1:cut+1].min(axis=1) <= 1.+1.e-12).sum() == check.subsonic_stations
  assert max(audit_annular_fluxes(s, e, case.ambient_pressure_Pa).max_relative_errors) < 1.e-8
  assert [c.weak_count for c in core.cells[-3:]] == [0, 1, 2]
  assert core.cells[0].start_station == 0 and core.cells[-1].end_station == len(s.x_m)-1
  still = _couple(case.with_conditions(crosswind_mps=(0., 0.)), core)
  assert still.shock_end_m > wind.shock_end_m > 0.
  for flow in (still, wind):
    assert flow.end_m > flow.shock_end_m and flow.audit.maximum_error < 1.e-8
    balances = cell_balances(flow)
    assert len(balances) == len(core.cells)
    assert all(a['outlet'] is b['inlet'] for a, b in zip(balances, balances[1:]))
    assert max(v for row in balances for k, v in row.items() if k.startswith('relative_')) < 1.e-8
    assert 'Mach 1 at the nozzle face' in sizing_summary(full_record(flow))
  ####
####


def test_sonic_face_refuses_bad_inputs_and_keeps_truncation_visible():
  case = _case(8, 1.5, 1.)
  e, march, pa = design_exit(case), case.march, case.ambient_pressure_Pa
  assert isinstance(e, m.SonicExit) and isinstance(march, m.SonicFaceStart)
  with pytest.raises(ValueError, match='underexpanded'):
    case.with_conditions(ambient_pressure_Pa=e.static_pressure_Pa)
  ####
  with pytest.raises(ValueError, match='converging'):
    case.with_nozzle(area_ratio=4.)
  ####
  with pytest.raises(ValueError, match='continuum'):
    case.with_conditions(ambient_pressure_Pa=0., crosswind_mps=(0., 0.))
  ####
  with pytest.raises(ValueError, match='density drop'):
    case.with_sonic_start()
  ####
  with pytest.raises(ValueError, match='density drop'):
    case.model_copy(update={'march': m.AnnularSettings(radial_relaxation=.25)}).with_sonic_start().with_mixed_start(1.)
  ####
  for invalid in (False, 'true', 1):
    with pytest.raises(ValueError):
      m.SonicFaceStart.model_validate({**march.model_dump(), 'sonic_inlet': invalid})
    ####
  ####
  with pytest.raises(ValueError, match='choked nozzle'):
    m.solve_mixed_train(e.model_copy(update={'mass_flow_rate_kgps': 1.1*e.mass_flow_rate_kgps}), pa, march)
  ####
  with pytest.raises(ValueError, match='axial sonic'):
    m.solve_mixed_train(e, pa, march, exit_lip_slope=.02)
  ####
  with pytest.raises(ValueError, match='explicit sonic'):
    m.solve_mixed_train(e, pa, m.MixedStart(radial_relaxation=.25, mixed_handoff_diameters=1.))
  ####
  with pytest.raises(ValueError, match='choked converging'):
    m.solve_mixed_train(_exit(_case()), pa, march)
  ####
  with pytest.raises(ValueError, match='iteration limit'):
    solve_full_plume(_case(8, 1.5, 1., max_iterations=1))
  ####
  short = solve_full_plume(_case(8, 1.5, 1., max_cells=1))
  assert short.core.route == 'partial' and short.core.stop == AnnularStop.CELLS.value
  assert len(short.core.cells) == 1 and short.shock_end_m is None and short.end_m is None
####


def test_temperature_sweep_reuses_only_identical_dimensionless_inlets():
  c = _case(rings=12)
  cold, hot = (c.with_conditions(total_temperature_K=t) for t in (500., 1500.))
  m._stationary_faces.cache_clear()
  first = m._inlet(_exit(cold), cold.ambient_pressure_Pa, cold.march)
  second = m._inlet(_exit(hot), hot.ambient_pressure_Pa, hot.march)
  info = m._stationary_faces.cache_info()
  assert info.hits == 1 and info.misses == 1
  assert first.check.iterations == second.check.iterations
  assert first.check.stationary_residual == second.check.stationary_residual
  for name, scale in (('static_pressure_Pa', 1.), ('mach', 1.), ('static_temperature_K', 3.),
                      ('density_kgpm3', 1./3.), ('axial_velocity_mps', np.sqrt(3.))):
    a, b = getattr(first.sections, name), getattr(second.sections, name)
    assert not np.shares_memory(a, b)
    np.testing.assert_allclose(a*scale, b, rtol=1.e-12)
  ####
  settings = hot.march.model_copy(update={'max_iterations': 1})
  with pytest.raises(ValueError, match='iteration limit'):
    m._inlet(_exit(hot), hot.ambient_pressure_Pa, settings)
  ####
  assert m._stationary_faces.cache_info().misses == 2
  m._stationary_faces.cache_clear()
  independent = m._inlet(_exit(hot), hot.ambient_pressure_Pa, hot.march)
  assert independent.check == second.check
  for name in vars(second.sections):
    np.testing.assert_array_equal(getattr(independent.sections, name), getattr(second.sections, name))
  ####
####


@pytest.mark.parametrize('area, ratio', [(1., 1.5), (1.2750217, .677)])
def test_pressure_ramp_is_explicit_and_retains_the_physical_inlet(area, ratio):
  source = _case(8, ratio, area)
  assert 'pressure_ramp_steps_per_ring' not in source.march.model_dump()
  for invalid in (True, 0, -1, 1.5):
    with pytest.raises(ValueError):
      source.with_mixed_start(1., pressure_ramp_steps_per_ring=invalid)
    ####
  ####
  c = source.with_mixed_start(1., pressure_ramp_steps_per_ring=40)
  assert isinstance(c.march, m.RampedStart)
  assert isinstance(c.march, m.SonicFaceStart) == (area == 1.)
  assert isinstance(c.march, m.RampedSonicFaceStart) == (area == 1.)
  assert FullPlumeCase.model_validate_json(c.model_dump_json(), strict=True) == c
  assert design_exit(c) == design_exit(source)
  assert c.with_mixed_start(1.) is c
  expected = solve_full_plume(source)
  solved = solve_full_plume(c)
  assert solved.core.route == expected.core.route == 'train'
  assert solved.shock_end_m == pytest.approx(expected.shock_end_m, rel=1.e-5)
  assert solved.audit.maximum_error < 1.e-7
  check = solved.core.grids[0].mixed
  assert check and 40*8 < check.iterations <= c.march.max_iterations
  assert check.minimum_outgoing_axial_mach > 1.001 and check.stationary_residual <= 1.e-8
  assert 'Pressure ramp of 40' in sizing_summary(full_record(solved))
####


def test_ramp_history_is_discarded_and_counted_in_the_iteration_limit(monkeypatch):
  opts = m.RampedStart(rings=8, mixed_handoff_diameters=1., radial_relaxation=.25, pressure_ramp_steps_per_ring=2)
  domain = m._Domain(2., 1.4, 1.5, opts)
  target = domain.pa
  visited = []

  def fail_at_step(q, area):
    visited.append(domain.pa)
    if len(visited) == 3:
      raise ValueError('Test failed predictor')
    ####
    return np.zeros_like(q), np.zeros_like(area), np.ones_like(area)
  ####

  monkeypatch.setattr(domain, 'residual', fail_at_step)
  with pytest.raises(ValueError, match='Test failed predictor'):
    domain.stationary()
  ####
  assert domain.pa == target and target < visited[-1] < visited[0] == visited[1] < 1./1.4
  assert np.all(domain.area == 1.)
  short = opts.model_copy(update={'max_iterations': 16})
  with pytest.raises(ValueError, match='startup exhausted budget'):
    m._Domain(2., 1.4, 1.5, short).stationary()
  ####
  uniform = m._Domain(2., 1.4, 1., opts)
  count, _, *_ = uniform.stationary()
  assert count == 16+50
####


def test_two_sided_riemann_trace_reflects_only_the_axial_direction():
  # Left and right shocks, fans and contacts must take the tangential
  # speed and density from the correct side of the material boundary.
  g = 1.4
  left = np.array([[1., 2., .1, 1./g], [1., .5, .3, 1./g], [2., .3, .4, 2.], [1., 3., .7, .9/g]]).T
  right = np.array([[8./3., .75, -.2, 4.5/g], [.7**5, 2., .6, .7**7/g],
                    [1., .3, -.5, 2.], [.9, 4., 0., .8/g]]).T

  def mirror(w):
    return w*np.array([1., -1., 1., 1.])[:, None]
  ####

  a = np.concatenate((left, mirror(right)), axis=1)
  b = np.concatenate((right, mirror(left)), axis=1)
  with pytest.raises(ValueError, match='forward Riemann'):
    m._axial_face(a, b, g)
  ####
  originals = a.copy(), b.copy()
  trace = m._axial_face(a, b, g, two_sided=True)
  np.testing.assert_array_equal(a, originals[0])
  np.testing.assert_array_equal(b, originals[1])
  # A stationary shock has two valid one-sided traces at zero speed.
  # They must agree on every flux, including tangential momentum.
  for w in (trace[:, 0], mirror(trace[:, 4:5])[:, 0]):
    rho, u, v, p = w
    assert (rho*u, rho*u*u+p, rho*u*v) == pytest.approx((2., 4.+1./g, .2))
    assert g*p/((g-1.)*rho)+.5*(u*u+v*v) == pytest.approx(4.505)
  ####
  np.testing.assert_allclose(trace[:, 5:], mirror(trace[:, 1:4]), rtol=1.e-11)
  # A moving shock selects a unique upstream or compressed state.
  for shift, expected in ((.1, left[:, 0]), (-.1, np.array([8./3., .75, .1, 4.5/g]))):
    change = np.array([0., shift, 0., 0.])
    up, down = (left[:, 0]+change)[:, None], (right[:, 0]+change)[:, None]
    reflected = m._axial_face(mirror(down), mirror(up), g, two_sided=True)
    np.testing.assert_allclose(mirror(reflected)[:, 0], expected+change, rtol=1.e-11)
  ####
  np.testing.assert_allclose(trace[:, :4], m._axial_face(left, right, g), rtol=1.e-11)
  np.testing.assert_allclose(trace[:, 6], [2., -.3, .4, 2.], rtol=1.e-11)
  np.testing.assert_allclose(trace[:, 5], [(11/12)**5, -11/12, .3, (11/12)**7/g], rtol=1.e-11)
  # The two-sided iteration can pass through rest without dividing by
  # velocity or changing the zero mass flux into a positive one.
  resting = np.array([1., 0., .1, 1./g])[:, None]
  with np.errstate(all='raise'):
    np.testing.assert_allclose(m._axial_face(resting, resting, g, two_sided=True), resting)
  ####
  with pytest.raises(ValueError, match='forward Riemann'):
    m._axial_face(resting, resting, g)
  ####
####


@pytest.mark.parametrize('area, ratio', [(1., 1.5), (1.2750217, .677)])
def test_two_sided_relaxation_preserves_the_inlet_and_stationary_checks(area, ratio):
  c = _case(8, ratio, area)
  original = c.with_mixed_start(1., pressure_ramp_steps_per_ring=40)
  alternate = original.with_mixed_start(1., axial_relaxation='two-sided')
  assert isinstance(alternate.march, m.TwoSidedStart)
  assert isinstance(alternate.march, m.SonicFaceStart) == (area == 1.)
  assert isinstance(alternate.march, m.TwoSidedSonicFaceStart) == (area == 1.)
  assert FullPlumeCase.model_validate_json(alternate.model_dump_json(), strict=True) == alternate
  assert design_exit(alternate) == design_exit(original)
  assert 'axial_relaxation' not in original.march.model_dump()
  with pytest.raises(ValueError):
    c.with_mixed_start(1., axial_relaxation='two-sided')
  ####
  a, b = solve_full_plume(original), solve_full_plume(alternate)
  assert a.core.route == b.core.route == 'train'
  assert a.completed_cells == b.completed_cells and a.shock_end_m == b.shock_end_m
  assert a.audit.maximum_error == b.audit.maximum_error
  assert b.core.grids[0].mixed == a.core.grids[0].mixed
  assert 'Two-sided contact during iteration only' in sizing_summary(full_record(b))
####


def test_two_sided_relaxation_requires_two_forward_checks_and_rejects_a_reversing_final_face(monkeypatch):
  options = m.TwoSidedStart(mixed_handoff_diameters=1., rings=8, radial_relaxation=.25,
                            pressure_ramp_steps_per_ring=2, axial_relaxation='two-sided')
  domain = m._Domain(2., 1.4, 1., options)
  evaluate = domain.residual
  observed = []

  def checked(*args, **kwargs):
    if kwargs.get('forward_only'):
      observed.append(len(observed))
    ####
    return evaluate(*args, **kwargs)
  ####

  monkeypatch.setattr(domain, 'residual', checked)
  iterations, err, *_ = domain.stationary()
  assert iterations == 16+50 and err < 1.e-8 and len(observed) == 2

  def adverse(*args, **kwargs):
    if kwargs.get('forward_only'):
      left = np.array([1., -.1, 0., 1./1.4])[:, None]
      m._axial_face(left, left, 1.4)
    ####
    return evaluate(*args, **kwargs)
  ####

  monkeypatch.setattr(domain, 'residual', adverse)
  with pytest.raises(ValueError, match='forward Riemann'):
    domain.stationary()
  ####
####
