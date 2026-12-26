"""Control-volume checks independent of the annular marching update."""

from dataclasses import replace

import numpy as np
import pytest

from exhaust_plume.models.nozzle import NozzleExitInput, derive_uniform_nozzle_exit
from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.shock_train import (
  AnnularSettings, AnnularStop, audit_annular_fluxes, solve_annular_train,
)


def _exit(radius=.06, mach=3.8):
  return derive_uniform_nozzle_exit(NozzleExitInput(
    mach=mach, total_pressure_Pa=2026500., total_temperature_K=800., exit_radius_m=radius,
  ), CaloricallyPerfectGas.dry_air())
####


def _run(ratio=1.2, radius=.06, damping=.25, **settings):
  e = _exit(radius)
  return solve_annular_train(e, e.static_pressure_Pa/ratio,
                             AnnularSettings(radial_relaxation=damping, rings=16, **settings))
####


@pytest.mark.parametrize('ratio', [.85, 1.2])
def test_every_annular_section_carries_flux_and_the_actual_oscillating_profile(ratio):
  result = _run(ratio)
  s, e, pa = result.sections, result.exit_state, result.ambient_pressure_Pa
  assert result.stop == AnnularStop.DECAY and len(result.cells) > 3
  assert result.cells[-1].end_x_m == result.shock_train_end_x_m == s.x_m[-1]
  assert s.x_m[0] == 0 and np.all(np.diff(s.x_m) > 0)
  assert np.allclose(s.static_pressure_Pa[0], e.static_pressure_Pa)
  assert np.allclose(s.axial_velocity_mps[0], e.axial_velocity_mps)
  assert np.all(s.radial_velocity_mps[0] == 0)
  assert np.all(np.diff(s.outer_radius_m, axis=1) > 0)
  assert np.sign(s.outer_radius_m[1, -1]-e.radius_m) == np.sign(ratio-1)
  area = np.pi*np.diff(s.outer_radius_m**2, axis=1, prepend=0.)
  gas = e.gas
  # Use the gas law and Mach field, independently of the stored density and kinetic energy.
  density = s.static_pressure_Pa/(gas.specific_gas_constant_JpkgK*s.static_temperature_K)
  np.testing.assert_allclose(s.density_kgpm3, density, rtol=1.e-12)
  mass = density*s.axial_velocity_mps*area
  target = e.mass_flow_rate_kgps*np.diff(np.linspace(0., 1., result.settings.rings+1)**2)
  np.testing.assert_allclose(mass/target, 1., rtol=1.e-10)
  net = np.sum(mass*s.axial_velocity_mps + (s.static_pressure_Pa-pa)*area, axis=1)
  inlet = e.mass_flow_rate_kgps*e.axial_velocity_mps + (e.static_pressure_Pa-pa)*e.area_m2
  np.testing.assert_allclose(net, inlet, rtol=1.e-10)
  t0 = s.static_temperature_K*(1 + .5*(gas.gamma-1)*s.mach**2)
  np.testing.assert_allclose(t0, e.total_temperature_K, rtol=1.e-10)
  assert max(result.fluxes.max_relative_errors) < 1.e-10
  counts = 0
  for i, cell in enumerate(result.cells):
    a, b = cell.start_station, cell.end_station
    if i:
      assert a == result.cells[i-1].end_station
      assert cell.inlet_total_pressure_Pa == result.cells[i-1].outlet_total_pressure_Pa
      assert np.ptp(s.static_pressure_Pa[a]) > 0
    ####
    p = s.static_pressure_Pa[a:b+1]
    assert p.min() == cell.minimum_pressure_Pa < pa < cell.maximum_pressure_Pa == p.max()
    assert cell.inlet_total_pressure_Pa > cell.outlet_total_pressure_Pa
    counts = counts+1 if np.max(np.abs(p/pa-1)) <= .01 else 0
    assert counts == cell.weak_count
    assert (cell is result.cells[-1]) == (counts == 2)
  ####
  # A changed radial kinetic energy and a changed mass must be detected.
  assert audit_annular_fluxes(replace(s, radial_velocity_mps=0*s.radial_velocity_mps), e, pa).max_relative_errors[2] > 1.e-6
  assert audit_annular_fluxes(replace(s, outer_radius_m=s.outer_radius_m*1.1), e, pa).max_relative_errors[0] > .2
####


def test_first_handoff_and_all_its_upstream_profiles_are_independent_of_requested_budget():
  capped, longer = _run(max_cells=1), _run(max_cells=3)
  assert capped.stop == AnnularStop.CELLS and capped.shock_train_end_x_m is None
  assert longer.cells[0] == capped.cells[0]
  for field, values in vars(capped.sections).items():
    np.testing.assert_array_equal(values, getattr(longer.sections, field)[:len(values)])
  ####
  x = capped.cells[0].end_x_m
  assert longer.sample(x, 0.).cell_index == 2
  assert longer.sample(x, 0.).static_pressure_Pa == capped.sample(x, 0.).static_pressure_Pa
  assert longer.sample_xyz(0., .03, .04) == longer.sample(0., .05)
  radius = float(capped.sections.outer_radius_m[-1, -1])
  assert capped.sample(x, radius).ring_index == capped.settings.rings-1
  assert capped.sample(x, radius+1.e-7) is None and capped.sample(x+1.e-7, 0) is None
  assert capped.sample(0, -.1) is None
  with pytest.raises(ValueError):
    capped.sample(float('nan'), 0)
  ####
####


def test_matching_domain_step_and_local_sonic_stops_are_not_pressure_decay():
  matched = _run(ratio=1.)
  assert matched.stop == AnnularStop.MATCHED and not matched.cells and matched.shock_train_end_x_m == 0.
  domain = _run(max_axial_distance_m=.14)
  assert domain.stop == AnnularStop.DOMAIN and domain.sections.x_m[-1] == pytest.approx(.14)
  steps = _run(max_steps=10)
  assert steps.stop == AnnularStop.STEPS and len(steps.sections.x_m) == 11
  sonic = _run(ratio=.25)
  assert sonic.stop == AnnularStop.SONIC
  for result in (sonic, domain, steps):
    assert result.shock_train_end_x_m is None
    assert max(result.fluxes.max_relative_errors) < 1.e-10
  ####
####


def test_no_artificial_endpoint_and_similarity_under_radius_scaling():
  first = _run(damping=0., max_cells=5)
  second = _run(damping=0., max_cells=5, radius=.6)
  assert first.stop == second.stop == AnnularStop.CELLS
  np.testing.assert_allclose(first.sections.x_m*10, second.sections.x_m)
  np.testing.assert_allclose(first.sections.static_pressure_Pa, second.sections.static_pressure_Pa)
  assert first.cells[-1].peak_departure_ratio > .01
  assert _run(max_cells=5).cells[-1].peak_departure_ratio < first.cells[-1].peak_departure_ratio
####


def test_reject_invalid_inputs():
  for values in ({'radial_relaxation': -1.}, {'radial_relaxation': float('nan')}, {'rings': 2},
                 {'max_cells': True}, {'cfl': .95}, {'max_axial_distance_m': -1.}, {'persistence_cells': 0}):
    with pytest.raises(ValueError):
      AnnularSettings.model_validate({'radial_relaxation': .25, **values})
    ####
  ####
  options = AnnularSettings(radial_relaxation=.25)
  with pytest.raises(ValueError, match='ambient'):
    solve_annular_train(_exit(), 0., options)
  ####
  with pytest.raises(ValueError, match='Inconsistent'):
    solve_annular_train(_exit().model_copy(update={'mass_flow_rate_kgps': 1.}), 15000., options)
  ####
####


@pytest.mark.parametrize('mach,ratio', [(6.1, .098), (5., .04), (3.8, .1)])
def test_strong_compression_rejects_bad_trials_without_appending_or_certifying_a_cell(mach, ratio):
  e = _exit(mach=mach)
  lengths = []
  for cfl in (.55, .15):
    run = solve_annular_train(e, e.static_pressure_Pa/ratio, AnnularSettings(radial_relaxation=.25, rings=32, cfl=cfl))
    assert run.rejected_steps > 0 and len(run.sections.x_m) > 1
    assert run.stop == AnnularStop.SONIC and run.shock_train_end_x_m is None
    assert not run.cells
    assert np.all(np.diff(run.sections.x_m) > 0) and np.all(np.diff(run.sections.outer_radius_m, axis=1) > 0)
    s = run.sections
    assert np.min(s.axial_velocity_mps/np.sqrt(e.gas.gamma*s.static_pressure_Pa/s.density_kgpm3)) > 1.001
    assert np.min(s.static_pressure_Pa) > 0 and np.min(s.static_temperature_K) > 0
    assert max(audit_annular_fluxes(s, e, e.static_pressure_Pa/ratio).max_relative_errors) < 1.e-9
    lengths.append(s.x_m[-1])
  ####
  assert lengths[0] == pytest.approx(lengths[1], rel=.01)
####
