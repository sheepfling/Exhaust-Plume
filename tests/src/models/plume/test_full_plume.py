"""Conservation, limiting solutions and regime changes of the complete extent model."""

from dataclasses import replace
from math import pi, sqrt, tan, radians

import numpy as np
import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.nozzle import AxisymmetricNozzleContour, NozzleGeometry, ThroatConfiguration, calc_mass_flow_rate
from exhaust_plume.models.plume.curved_plume import (
  AmbientState, CurvedPlumeOptions, CurvedPlumeSource, DevelopingShearForcedEntrainment, UniformAmbientField, solveCurvedPlume,
)
from exhaust_plume.models.plume.full_plume import audit_plume, solve_full_plume, terminal_dilution, with_crossflow
from exhaust_plume.models.plume.full_source import (
  ConvergentNozzle, ExtentCriteria, FullPlumeCase, PlumeMixing, PressureTrial, SonicExit, choking_back_pressure_Pa, design_exit, discharge,
)
from exhaust_plume.models.shock_train.annular import AnnularSettings, solve_annular_train


def _case(*, ratio=1.2, wind=40., family='round', area=.01, ar=9., **opts):
  geom = NozzleGeometry(throat=ThroatConfiguration(area_m2=area), exit_area_m2=area*ar)
  contour = None
  if family != 'round':
    a, b = geom.throat.equivalent_radius_m, geom.exit_radius_m
    length = (b-a)/tan(radians(12.))
    middle = .5 if family == 'cone' else .68
    contour = AxisymmetricNozzleContour(geometry_id='profile', x_stations_m=(0., .5*length, length), wall_radii_m=(a, a+(b-a)*middle, b))
  ####
  values = dict(case_id='ideal', geometry=geom, family=family, contour=contour, gas=CaloricallyPerfectGas.dry_air(),
                total_temperature_K=800., total_pressure_Pa=2026500., ambient_temperature_K=300.,
                wind_mps=(0., wind, 0.), march=AnnularSettings(radial_relaxation=.25, rings=16))
  values.update(opts)
  if 'ambient_pressure_Pa' not in values:
    values['ambient_pressure_Pa'] = design_exit(FullPlumeCase(**values, ambient_pressure_Pa=1.)).static_pressure_Pa/ratio
  ####
  return FullPlumeCase.model_validate(values)
####


@pytest.mark.parametrize('ratio', [.85, 1.0, 1.2])
def test_straight_limit_exact_mass_growth_and_independent_last_threshold(ratio):
  case = _case(wind=0., ratio=ratio, mixing=PlumeMixing(initial_development=1.))
  result = solve_full_plume(case)
  e, s = result.core.source, result.sections
  rho_a = case.ambient_pressure_Pa/(case.ambient_gas.specific_gas_constant_JpkgK*case.ambient_temperature_K)
  # In still air radius and speed cancel out of the entrainment derivative.
  derivative = 2*case.mixing.shear_coefficient*sqrt(pi*rho_a*e.thrust_N)
  np.testing.assert_allclose(s.entrained_kgps, derivative*s.arc_m, rtol=2.e-9, atol=1.e-10)
  np.testing.assert_allclose(s.arc_m, s.center_m[:, 0], rtol=1.e-12)
  assert not np.any(s.center_m[:, 1:])
  assert result.stop == 'mixed-to-thresholds'
  assert result.end_m == pytest.approx((1/case.extent.exhaust_fraction-1)*e.mass_flow_kgps/derivative, rel=2.e-9)
  if ratio == 1.:
    assert result.shock_end_m == 0. and not result.core.cells
  else:
    ref = solve_annular_train(e.design, case.ambient_pressure_Pa, case.march)
    assert result.completed_cells == len(ref.cells) > 1
    assert 0 < result.shock_end_m < ref.shock_train_end_x_m < result.end_m
    assert result.core.cells[-1].weak_count == 2
    assert s.core_radius_m[result.core.cells[-1].end_station] == 0.
    # For exponent one the exact phase integral is x = s + E s²/(2 m).
    distance = result.shock_end_m
    assert distance+.5*derivative*distance**2/e.mass_flow_kgps == pytest.approx(ref.shock_train_end_x_m, rel=2.e-8)
  ####
####


@pytest.mark.parametrize('wind', [0., 50.])
def test_pressure_matched_model_reproduces_independent_arc_length_integrator(wind):
  case = _case(wind=wind, ratio=1.)
  result = solve_full_plume(case)
  e, s = result.core.source, result.sections
  mix, g, a = case.mixing, case.gas, case.ambient_gas
  reference = solveCurvedPlume(
    source=CurvedPlumeSource(
      position_m=np.zeros(3), velocity_mps=np.array([e.speed_mps, 0., 0.]), mass_flow_kgps=e.mass_flow_kgps,
      temperature_K=e.temperature_K, static_pressure_Pa=e.pressure_Pa,
      specific_heat_JpkgK=g.specific_heat_pressure_JpkgK, gas_constant_JpkgK=g.specific_gas_constant_JpkgK,
    ),
    ambient_field=UniformAmbientField(AmbientState.fromIdealGas(
      pressure_Pa=case.ambient_pressure_Pa, temperature_K=case.ambient_temperature_K, velocity_mps=case.wind_mps,
      specific_heat_JpkgK=a.specific_heat_pressure_JpkgK, gas_constant_JpkgK=a.specific_gas_constant_JpkgK,
    )),
    entrainment_model=DevelopingShearForcedEntrainment(
      shear_coefficient=mix.shear_coefficient, forced_coefficient=mix.crossflow_coefficient,
      initial_development_fraction=mix.initial_development, development_length_m=mix.development_diameters*e.diameter_m,
    ),
    options=CurvedPlumeOptions(max_arc_length_m=result.end_m, number_of_stations=7, relative_tolerance=1.e-10, absolute_tolerance=1.e-11),
  )
  final = reference.stations[-1]
  np.testing.assert_allclose(s.center_m[-1], final.position_m, rtol=1.e-8, atol=1.e-10)
  assert s.layer_temperature_K[-1] == pytest.approx(final.temperature_K, rel=1.e-8)
  assert s.radius_m[-1] == pytest.approx(final.radius_m, rel=1.e-8)
  assert s.layer_exhaust_fraction[-1] == pytest.approx(final.exhaust_mass_fraction, rel=1.e-8)
####


def test_vector_flux_entrainment_and_provenance_survive_core_to_layer_transfer():
  case = _case(wind=60.)
  result = solve_full_plume(case)
  s, core, src = result.sections, result.core.sections, result.core.source
  assert result.audit.maximum_error < 1.e-11
  assert np.all(np.diff(s.center_m[:, 0]) > 0) and np.all(np.diff(s.center_m[:, 1]) > 0)
  assert s.center_m[result.core.cells[0].end_station, 1] > 0
  # Rebuild flux on individual disks from independent area and velocity histories.
  for k in (0, 1, *[cell.end_station for cell in result.core.cells], len(s.arc_m)-1):
    tracer = s.layer_mass_flow_kgps[k]*s.layer_exhaust_fraction[k]
    force = s.layer_mass_flow_kgps[k]*s.layer_velocity_mps[k]
    if k < len(core.x_m):
      area = pi*np.diff((s.core_scale[k]*core.outer_radius_m[k])**2, prepend=0.)
      m = area*core.density_kgpm3[k]*core.axial_velocity_mps[k]
      tracer += m.sum()
      force += (m*core.axial_velocity_mps[k]+area*(core.static_pressure_Pa[k]-case.ambient_pressure_Pa)).sum()
    ####
    assert tracer == pytest.approx(src.mass_flow_kgps, rel=1.e-11)
    target = [src.thrust_N, s.entrained_kgps[k]*case.wind_speed, 0.]
    np.testing.assert_allclose(force*s.tangent[k], target, rtol=1.e-10, atol=1.e-10)
  ####
  with pytest.raises(ValueError, match='conservation'):
    audit_plume(case, result.core, replace(s, layer_temperature_K=s.layer_temperature_K*1.05))
  ####
  with pytest.raises(ValueError, match='conservation'):
    audit_plume(case, result.core, replace(s, layer_exhaust_fraction=s.layer_exhaust_fraction*.9))
  ####
  with pytest.raises(ValueError):
    s.arc_m[0] = 1.
  ####
####


@pytest.mark.parametrize('family', ['cone', 'bell', 'wide'])
def test_projected_exit_obeys_choked_flow_and_resolves_radial_angles(family):
  case = _case(family=family)
  e, gas = design_exit(case), case.gas
  mass = calc_mass_flow_rate(area_m2=.01, mach=1., total_pressure_Pa=case.total_pressure_Pa, total_temperature_K=case.total_temperature_K,
                             gamma=gas.gamma, specific_gas_constant_JpkgK=gas.specific_gas_constant_JpkgK)
  assert e.mass_flow_rate_kgps == pytest.approx(mass, rel=1.e-8)
  profile = solve_annular_train(e, case.ambient_pressure_Pa, case.march, exit_lip_slope=case.lip_slope)
  s = profile.sections
  assert np.all(np.diff(s.radial_velocity_mps[0]) > 0) and np.all(np.diff(s.axial_velocity_mps[0]) < 0)
  np.testing.assert_allclose(np.hypot(s.axial_velocity_mps[0], s.radial_velocity_mps[0]), e.velocity_mps, rtol=1.e-11)
  assert profile.fluxes.mass_flow_kgps[0] == pytest.approx(mass, rel=1.e-8)
  assert max(profile.fluxes.max_relative_errors) < 1.e-11
  assert e.mach < design_exit(_case()).mach
  with pytest.raises(ValueError, match='profile'):
    solve_annular_train(e, case.ambient_pressure_Pa, case.march)
  ####
####


def test_normal_shock_transition_preserves_exit_flux_and_unchoked_limit():
  ref = discharge(_case())
  pa = ref.normal_shock_pressure_Pa
  sup = discharge(_case(ambient_pressure_Pa=pa*(1-1.e-10)))
  sub = discharge(_case(ambient_pressure_Pa=pa))
  assert sup.branch == 'supersonic' and sub.branch == 'internal-shock'
  assert sub.mach < 1. < sup.mach
  assert sub.thrust_N == pytest.approx(sup.thrust_N, rel=1.e-9)
  assert sub.energy_W == pytest.approx(sup.energy_W, rel=1.e-9)
  assert sub.mass_flow_kgps == sup.mass_flow_kgps
  low = discharge(_case(ambient_pressure_Pa=2026499.))
  assert low.branch == 'unchoked' and 0 < low.mass_flow_kgps < sup.mass_flow_kgps
  assert solve_full_plume(_case(ambient_pressure_Pa=pa)).shock_end_m == 0.
####


@pytest.mark.parametrize('ratio', [.04, 25., 500.])
def test_unresolved_pressure_adjustment_is_explicit_and_keeps_no_wave_claim(ratio):
  case = _case(ratio=ratio, ar=25., unresolved_envelope=True, max_train_pressure_ratio=4.)
  result = solve_full_plume(case)
  assert result.core.route == 'bulk'
  assert result.end_m and result.shock_end_m is None and not result.completed_cells
  assert result.audit.maximum_error < 1.e-10
  assert result.sections.radius_m[0] == pytest.approx(case.geometry.exit_radius_m)
  strict = solve_full_plume(case.model_copy(update={'unresolved_envelope': False}))
  assert strict.end_m is None and strict.shock_end_m is None
  assert strict.core.route in ('free', 'partial')
####


def test_vacuum_size_is_only_a_density_window_and_rarefaction_disables_wash():
  vacuum = solve_full_plume(_case(ambient_pressure_Pa=0., wind=0.))
  assert vacuum.end_m is None and vacuum.shock_end_m is None
  assert vacuum.stop == 'density-window' and vacuum.core.stop == 'vacuum'
  s = vacuum.core.sections
  assert np.all(np.diff(s.outer_radius_m[:, -1]) > 0)
  assert np.all(np.diff(s.density_kgpm3[:, 0]) < 0)
  assert s.density_kgpm3[-1, 0]/s.density_kgpm3[0, 0] == pytest.approx(vacuum.case.extent.free_density_ratio, rel=1.e-9)
  assert vacuum.audit.maximum_error < 1.e-10
  thin = solve_full_plume(_case(ambient_pressure_Pa=.01, wind=50.))
  assert thin.core.stop == 'ambient-knudsen-limit' and thin.end_m is None
  assert not np.any(thin.sections.entrained_kgps) and not np.any(thin.sections.center_m[:, 1:])
  with pytest.raises(ValueError, match='vacuum'):
    _case(ambient_pressure_Pa=0., wind=50.)
  ####
####


def test_study_limits_only_truncate_and_last_temperature_crossing_is_used():
  stop = solve_full_plume(_case(march=AnnularSettings(radial_relaxation=.25, max_cells=2), unresolved_envelope=True))
  assert stop.stop == 'max-cell-limit' and stop.end_m is None and stop.shock_end_m is None
  assert stop.completed_cells == 2
  cut = solve_full_plume(_case(extent=ExtentCriteria(max_arc_length_m=.25)))
  assert cut.stop == 'spatial-domain-limit' and cut.sections.arc_m[-1] <= .25
  assert cut.shock_end_m is None and cut.end_m is None
  limited = _case(extent=ExtentCriteria(temperature_difference_K=2., exhaust_fraction=.5, relative_speed_mps=2500.))
  result = solve_full_plume(limited)
  t = result.sections.layer_temperature_K
  assert result.extent_driver == ('temperature',)
  assert max(t) > 320 and t[-1] == pytest.approx(302., abs=1.e-8)
  assert abs(t[-2]-limited.ambient_temperature_K) > 2.
  assert terminal_dilution(limited, result.core.source)['temperature'] > 0
####


def test_reflection_and_similarity_of_the_entire_sweep():
  a = solve_full_plume(_case(wind=50.))
  b = solve_full_plume(_case(wind=-50., area=.04))
  ratio = np.array([2., -2., 2.])
  np.testing.assert_allclose(a.sections.center_m*ratio, b.sections.center_m, rtol=1.e-8)
  np.testing.assert_allclose(a.sections.radius_m*2, b.sections.radius_m, rtol=1.e-8)
  np.testing.assert_allclose(a.sections.layer_temperature_K, b.sections.layer_temperature_K, rtol=1.e-8)
####


def test_refinement_disagreement_withholds_a_cell_claim_and_preserves_each_stop():
  case = _case(ratio=173.42, verification_rings=(64,), unresolved_envelope=True)
  result = solve_full_plume(case)
  assert [(g.rings, g.stop) for g in result.core.grids] == [(16, 'pressure-oscillation-decayed'), (64, 'axial-sonic-limit')]
  assert result.core.stop == 'grid-disagreement' and result.core.route == 'bulk'
  assert result.end_m and result.shock_end_m is None and not result.core.cells
  strict = solve_full_plume(case.model_copy(update={'unresolved_envelope': False}))
  assert strict.core.route == 'partial' and strict.end_m is None and strict.shock_end_m is None
  assert strict.core.grids == result.core.grids
  with pytest.raises(ValueError, match='distinct'):
    _case(verification_rings=(16, 64))
  ####
####


def test_pressure_trial_changes_step_without_replacing_the_rings_or_relaxation():
  trial = PressureTrial(rings=16, step_divisor=2, budget_multiplier=2)
  case = _case(verification_rings=(trial, 24))
  assert FullPlumeCase.model_validate_json(case.model_dump_json()) == case
  settings = trial.settings(case.march)
  assert settings.cfl == case.march.cfl/2 and settings.max_steps == 2*case.march.max_steps
  assert settings.radial_relaxation == case.march.radial_relaxation
  flow = solve_full_plume(case)
  assert flow.core.route == 'train'
  original, half, fine = flow.core.grids
  assert [(t.rings, t.step_divisor, t.budget_multiplier) for t in (original, half, fine)] == [
    (16, 1, 1), (16, 2, 2), (24, 1, 1),
  ]
  independent = solve_full_plume(case.model_copy(update={'march': settings, 'verification_rings': ()}))
  assert half.cells == independent.completed_cells and half.last_station_m == independent.core.x_m[-1]
  assert half.maximum_flux_error < 1.e-10
  for duplicate in ((16,), (PressureTrial(rings=16, budget_multiplier=2),), (trial, trial)):
    with pytest.raises(ValueError, match='distinct'):
      _case(verification_rings=duplicate)
    ####
  ####
  with pytest.raises(ValueError):
    PressureTrial(rings=16, step_divisor=0)
  ####
####


def test_standard_pressure_checks_extend_custom_grids_and_preserve_existing_budgets():
  half = PressureTrial(rings=192, step_divisor=2, budget_multiplier=3)
  original = _case(verification_rings=(half, 32, 40))
  checked = original.with_pressure_checks()
  fine = PressureTrial(rings=256, budget_multiplier=2)
  assert checked.verification_rings == (half, 32, 40, 64, 96, 128, 192, fine)
  assert checked.with_pressure_checks() is checked
  assert checked.march == original.march and original.verification_rings == (half, 32, 40)
  assert FullPlumeCase.model_validate_json(checked.model_dump_json(), strict=True) == checked
  for rings in (32, 64, 96, 128, 192, 256):
    base = original.model_copy(update={'march': original.march.model_copy(update={'rings': rings}), 'verification_rings': ()})
    case = base.with_pressure_checks()
    assert len(case.verification_rings) == 6 and case.with_pressure_checks() is case
    assert FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True) == case
  ####
####


def test_fine_pressure_checks_keep_the_standard_and_user_trials_without_duplicates():
  custom = PressureTrial(rings=384, budget_multiplier=6)
  base = _case(verification_rings=(custom, 36))
  checked = base.with_pressure_checks(fine=True)
  assert checked.verification_rings == (*base.with_pressure_checks().verification_rings,
                                         PressureTrial(rings=512, budget_multiplier=4))
  assert checked.with_pressure_checks(fine=True) is checked
  extended = base.with_pressure_checks(extended=True)
  assert extended.verification_rings == (*checked.verification_rings, PressureTrial(rings=1024, budget_multiplier=8))
  assert extended.with_pressure_checks(fine=True, extended=True) is extended
  assert checked.with_pressure_checks(extended=True) == extended
  assert checked.with_pressure_checks() is checked
  assert FullPlumeCase.model_validate_json(checked.model_dump_json(), strict=True) == checked
  end = base.model_copy(update={'march': base.march.model_copy(update={'rings': 512})})
  assert len(end.with_pressure_checks(fine=True).verification_rings) == len(checked.verification_rings)-1
####


def test_strong_expansion_has_no_implicit_pressure_or_cell_cutoff():
  from exhaust_plume.models.plume.full_plume import coupled_decay_distance

  case = _case(ratio=6., ar=4., verification_rings=(8, 32))
  result = solve_full_plume(case)
  assert result.core.route == 'train' and result.shock_end_m is not None
  assert len(result.core.grids) == 3 and len({g.cells for g in result.core.grids}) > 1
  for g in result.core.grids:
    assert g.reference_decay_m > 0 and g.maximum_flux_error < 1.e-9
    actual = solve_full_plume(_case(ratio=6., ar=4., march=case.march.model_copy(update={'rings': g.rings})))
    assert coupled_decay_distance(case, g.rings, g.reference_decay_m) == pytest.approx(actual.shock_end_m, rel=2.e-9)
  ####
####


@pytest.mark.parametrize('nodes', [4, 16, 32, 65])
def test_mixed_profile_integrates_exact_exhaust_concentration_even_with_plateau(nodes):
  from exhaust_plume.models.plume.full_profile import concentration
  from exhaust_plume.models.plume.full_source import RadialMixing

  f = np.array([.0004, .02, .5, .505, .51, .8, .96, .999, 1.])
  species, mass = concentration(RadialMixing(nodes=nodes), f)
  assert np.all(mass > 0) and np.all(np.diff(species, axis=1) <= 0)
  np.testing.assert_allclose(np.sum(mass, axis=1), 1., atol=5.e-16)
  np.testing.assert_allclose((species*mass).sum(axis=1), f, rtol=3.e-15)
  np.testing.assert_allclose(species[:, 0], np.minimum(1., f/.505))
  np.testing.assert_allclose(species[:-1, -1]/species[:-1, 0], .01)
  assert np.all(species[-1] == 1.)
####


@pytest.mark.parametrize('ratio', [.85, 1., 1.2])
@pytest.mark.parametrize('wind', [0., -50., 115.])
def test_actual_mixed_rings_conserve_all_fluxes_and_close_only_after_local_dilution(ratio, wind):
  from exhaust_plume.models.plume.full_source import RadialMixing

  case = _case(ratio=ratio, wind=wind, profile=RadialMixing())
  result = solve_full_plume(case)
  s, p = result.sections, result.profile
  assert p is not None and result.end_m is not None
  assert result.audit.maximum_error < 1.e-10
  assert np.min(np.diff(p.outer_radius_m[s.layer_mass_flow_kgps > 0], axis=1)) > 0.
  np.testing.assert_array_equal(p.outer_radius_m[:, -1], s.radius_m)
  # Independently integrate tracer and mixture momentum over the physical radii.
  dm = pi*np.diff(p.outer_radius_m**2, axis=1, prepend=s.core_radius_m[:, None]**2)*p.velocity_mps*p.density_kgpm3
  np.testing.assert_allclose(dm.sum(axis=1), s.layer_mass_flow_kgps, rtol=1.e-9, atol=1.e-11)
  np.testing.assert_allclose((p.exhaust_fraction*dm).sum(axis=1), s.layer_exhaust_fraction*s.layer_mass_flow_kgps, rtol=1.e-9, atol=1.e-11)
  np.testing.assert_allclose((p.velocity_mps*dm).sum(axis=1), s.layer_velocity_mps*s.layer_mass_flow_kgps, rtol=1.e-9, atol=1.e-9)
  assert p.exhaust_fraction[-1].max() == pytest.approx(.01)
  assert s.layer_exhaust_fraction[-1] == pytest.approx(.00505)
  assert np.all(abs(p.temperature_K[-1]-case.ambient_temperature_K) <= 10.+1.e-8)
  assert np.linalg.norm(s.tangent[-1]*p.velocity_mps[-1, :, None]-case.wind_mps, axis=1).max() < 20.+1.e-8
  bulk = solve_full_plume(case.model_copy(update={'profile': None}))
  mean = solve_full_plume(case.model_copy(update={'profile': RadialMixing(local_limits=False)}))
  assert mean.end_m == pytest.approx(bulk.end_m)
  assert result.end_m > mean.end_m and result.shock_end_m == mean.shock_end_m == bulk.shock_end_m
  with pytest.raises(ValueError, match='conservation'):
    audit_plume(case, result.core, s, replace(p, temperature_K=p.temperature_K*1.01))
  ####
  with pytest.raises(ValueError, match='Missing radial'):
    audit_plume(case, result.core, s)
  ####
####


@pytest.mark.parametrize('aligned', [False, True])
def test_last_thermal_crossing_matches_the_actual_gas_in_a_curved_plume(aligned):
  """Only the entrained mass carries wind energy, even in an exhaust-rich ring."""
  from exhaust_plume.models.plume.full_core import CoreFlow, _bulk
  from exhaust_plume.models.plume.full_plume import _couple
  from exhaust_plume.models.plume.full_source import RadialMixing

  case = _case(wind=50., profile=RadialMixing(), unresolved_envelope=True)
  case = case.with_nozzle(family='cone', area_ratio=25., lip_angle_deg=15.)
  pa = design_exit(case).static_pressure_Pa/.85
  case = case.with_conditions(ambient_pressure_Pa=pa, gamma=1.67, total_temperature_K=500.).with_mixing_limits(.02, 20., 40.)
  if aligned:
    case = case.with_concentration_edges((.5, .1, .05, .01))
  ####
  outlet = discharge(case)
  # Isolate the thermal event from grid-dependent pressure classification.
  sections, fade = _bulk(case, outlet)
  flow = _couple(case, CoreFlow(outlet, 'bulk', 'grid-disagreement', sections, fade_start_m=fade))
  q = np.log1p(flow.sections.entrained_kgps/outlet.mass_flow_kgps)
  target = terminal_dilution(case, outlet)['temperature']
  k = np.argmin(abs(q-target))
  assert k > 0 and q[k] == pytest.approx(target) and flow.profile is not None
  peak = np.max(abs(flow.profile.temperature_K-case.ambient_temperature_K), axis=1)
  assert peak[k-1] > 20.
  assert peak[k] == pytest.approx(20., abs=1.e-9)
  assert peak[k:].max() <= 20.+1.e-9
  assert flow.audit.maximum_error < 1.e-10
####


def test_local_terminal_roots_cover_heating_cooling_low_wind_and_shear_reversal():
  from exhaust_plume.models.plume.full_profile import _crossings

  rng = np.random.default_rng(835)
  for wind in (0., 1.e-8, 30., 100., 300.):
    for _ in range(6):
      j = 10**rng.uniform(.5, 3.15)
      cp, cpa = rng.uniform(850., 2400., 2)
      thermal = rng.uniform(-190., 1500.)
      speed, tol = 10**rng.uniform(-.3, 2.5, 2)
      rim = 10**rng.uniform(-3., -.03)
      limits = _crossings(j, wind, cp, cpa, thermal, speed, tol, 32, rim)
      for i, stop in enumerate(limits):
        # Resolve velocity vectors and static heat from specific enthalpy
        # independently of the polynomial representation used by the solver.
        mean = np.minimum(1., np.exp(-stop)*np.r_[1.+1.e-5, 1., np.geomspace(.999999, 1.e-5, 100)])[:, None]
        vel = np.hypot(j*mean, wind*(1-mean))
        tx, ty = j*mean/vel, wind*(1-mean)/vel
        f = np.geomspace(1., rim, 32)*np.minimum(1., 2*mean/(1+rim))
        u = f*j*tx+(1-f)*wind*ty
        enthalpy = f*cp*(300.+thermal)+(1.-f)*(cpa*300.+.5*wind**2)
        diff = (enthalpy-.5*u**2)/(f*cp+(1.-f)*cpa)-300.
        condition = np.max(np.hypot(u*tx, u*ty-wind)/speed if i == 0 else abs(diff)/tol, axis=1)
        assert np.all(condition[1:] <= 1.+1.e-8)
        if stop > 0:
          assert condition[0] > 1 and condition[1] == pytest.approx(1., abs=1.e-8)
        ####
      ####
    ####
  ####
####


def _converging(**opts):
  opening = ConvergentNozzle(family='circular-convergent', throat=ThroatConfiguration(area_m2=.01))
  return _case(geometry=opening, **opts)
####


@pytest.mark.parametrize('ar,family', [(1., 'round'), (1.275, 'round'), (4., 'cone'), (9., 'bell'), (64., 'round')])
@pytest.mark.parametrize('gamma', [1.2, 1.4, 1.67])
def test_choking_pressure_brackets_discharge_for_the_fixed_nozzle(ar, family, gamma):
  ref = _converging(ratio=1.1) if ar == 1. else _case(ar=ar, family=family)
  case = ref.model_copy(update={'gas': ref.gas.model_copy(update={'gamma': gamma})})
  limit = choking_back_pressure_Pa(case)
  assert 0. < limit < case.total_pressure_Pa
  design = design_exit(case)
  below, at, above = [discharge(case.model_copy(update={'ambient_pressure_Pa': factor*limit}))
                      for factor in (1.-1.e-9, 1., 1.+1.e-9)]
  assert below.branch == at.branch == ('sonic' if ar == 1. else 'internal-shock')
  assert below.mass_flow_kgps == at.mass_flow_kgps == pytest.approx(design.mass_flow_rate_kgps)
  assert above.branch == 'unchoked'
  assert 0. < above.mass_flow_kgps <= at.mass_flow_kgps*(1.+1.e-10)
  if ar == 1.:
    assert limit == design.static_pressure_Pa
  else:
    assert design.static_pressure_Pa < at.normal_shock_pressure_Pa < limit
    assert at.mach < 1. and at.pressure_Pa == limit
  ####
####


def test_convergent_orifice_preserves_sonic_flux_and_unchokes_continuously():
  case = _converging(ratio=1.)
  assert case == FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True)
  d = design_exit(case)
  assert isinstance(d, SonicExit)
  assert case.geometry.area_ratio == 1. and d.area_m2 == .01
  assert d.static_temperature_K == pytest.approx(case.total_temperature_K/1.2)
  assert d.static_pressure_Pa == pytest.approx(case.total_pressure_Pa/1.2**3.5)
  e = discharge(case)
  assert e.branch == 'sonic' and e.mach == 1. and e.normal_shock_pressure_Pa is None
  choked = calc_mass_flow_rate(area_m2=.01, mach=1., total_pressure_Pa=case.total_pressure_Pa,
                               total_temperature_K=case.total_temperature_K, gamma=case.gas.gamma,
                               specific_gas_constant_JpkgK=case.gas.specific_gas_constant_JpkgK)
  assert e.mass_flow_kgps == pytest.approx(choked, rel=1.e-12)
  assert solve_full_plume(case).core.route == 'matched'
  assert discharge(_converging(ambient_pressure_Pa=float(np.nextafter(e.pressure_Pa, np.inf)))).branch == 'sonic'
  for ratio in (.9, 1.-1.e-8):
    sub = _converging(ratio=ratio)
    result = solve_full_plume(sub)
    s = result.core.source
    assert s.branch == 'unchoked' and s.normal_shock_pressure_Pa is None and s.mach < 1.
    assert s.pressure_Pa == sub.ambient_pressure_Pa
    assert result.shock_end_m == 0 and result.end_m and result.audit.maximum_error < 1.e-10
  ####
  assert s.mass_flow_kgps == pytest.approx(e.mass_flow_kgps, rel=1.e-12)
  assert s.thrust_N == pytest.approx(e.thrust_N, rel=1.e-7)
  with pytest.raises(ValueError, match='no divergent contour'):
    _converging(family='cone')
  ####
####


def test_choked_opening_has_a_pressure_term_without_fictitious_waves():
  for back_pressure in (0., .01, 101325.):
    for allow_bulk in (False, True):
      case = _converging(ambient_pressure_Pa=back_pressure, unresolved_envelope=allow_bulk, wind=50. if back_pressure else 0.)
      result = solve_full_plume(case)
      e = result.core.source
      assert e.mach == 1. and e.branch == 'sonic' and e.normal_shock_pressure_Pa is None
      assert e.thrust_N == pytest.approx(e.mass_flow_kgps*e.speed_mps+(e.pressure_Pa-back_pressure)*.01)
      assert result.audit.maximum_error < 1.e-10
      assert not result.completed_cells and not result.core.grids and result.shock_end_m is None
      if back_pressure == 101325. and allow_bulk:
        assert result.core.route == 'bulk' and result.core.stop == 'sonic-exit' and result.end_m
        assert result.sections.center_m[-1, 1] > 0
      else:
        assert result.core.route == 'free' and result.end_m is None
        assert not np.any(result.sections.center_m[:, 1:])
      ####
    ####
  ####
####


def test_new_crossflow_control_agrees_with_a_fresh_solve():
  flow = solve_full_plume(_case(mixing=PlumeMixing(crossflow_coefficient=1.)))
  control = with_crossflow(flow, .3)
  direct = solve_full_plume(_case())
  assert flow.core is control.core and control.case == direct.case
  assert flow.shock_end_m < control.shock_end_m < flow.end_m < control.end_m
  assert control.audit == direct.audit
  for field, array in vars(direct.sections).items():
    np.testing.assert_array_equal(getattr(control.sections, field), array)
  ####
  for invalid in (-1., np.nan, np.inf):
    with pytest.raises(ValueError):
      with_crossflow(flow, invalid)
    ####
  ####
####


@pytest.mark.parametrize('family', ['round', 'cone', 'bell', 'wide', 'converging'])
@pytest.mark.parametrize('wind', [0., 50.])
def test_resized_nozzle_has_similar_geometry_properties_and_fluxes(family, wind):
  from exhaust_plume.models.plume.full_source import RadialMixing
  from exhaust_plume.products._visual_full import full_record

  opts = dict(wind=wind, unresolved_envelope=True, profile=RadialMixing(nodes=16))
  case = _converging(**opts) if family == 'converging' else _case(family=family, **opts)
  before = case.model_dump_json()
  d = 2*case.geometry.exit_radius_m
  factor = .713
  updated = case.with_exit_diameter(d*factor)
  assert updated.geometry.area_ratio == pytest.approx(case.geometry.area_ratio)
  assert updated.lip_slope == pytest.approx(case.lip_slope)
  assert updated.geometry.throat.area_m2 == pytest.approx(case.geometry.throat.area_m2*factor**2)
  assert updated.geometry.geometry_id != case.geometry.geometry_id and updated.case_id != case.case_id
  assert updated.ambient_knudsen == pytest.approx(case.ambient_knudsen/factor)
  if case.contour:
    np.testing.assert_allclose(updated.contour.wall_radii_m, np.array(case.contour.wall_radii_m)*factor)
    np.testing.assert_allclose(updated.contour.x_stations_m, np.array(case.contour.x_stations_m)*factor)
  ####
  assert updated == FullPlumeCase.model_validate_json(updated.model_dump_json(), strict=True)
  assert before == case.model_dump_json()
  old = full_record(solve_full_plume(case))
  new = full_record(solve_full_plume(updated))
  assert new['route'] == old['route'] and new['wave_count'] == old['wave_count']
  for key in ('mass_flow_kgps', 'thrust_N', 'energy_W'):
    assert new['exit'][key] == pytest.approx(old['exit'][key]*factor**2, rel=1.e-9)
  ####
  for key, val in old['ranges'].items():
    np.testing.assert_allclose(new['ranges'][key], val, rtol=1.e-6)
  ####
  for key, val in old['retained'].items():
    np.testing.assert_allclose(new['retained'][key], np.array(val)*factor**(3 if key == 'volume_m3' else 1), rtol=1.e-6, atol=1.e-12)
  ####
  for a, b in zip(old['concentration_regions'], new['concentration_regions'], strict=True):
    for key in ('last_arc_m', 'volume_m3', 'maximum_diameter_m', 'widest_at_m'):
      assert b[key] == pytest.approx(a[key]*factor**(3 if key == 'volume_m3' else 1), rel=1.e-6)
    ####
  ####
####


def test_resize_recomputes_ambient_regime_and_preserves_distance_limits():
  source = _case(ambient_pressure_Pa=1., unresolved_envelope=True)
  narrow = source.with_exit_diameter(.1)
  wide = narrow.with_exit_diameter(2.)
  assert narrow.ambient_knudsen > source.knudsen_limit > wide.ambient_knudsen
  assert solve_full_plume(narrow).core.route == 'free'
  assert solve_full_plume(wide).core.route in ('train', 'bulk')
  limited = _case(extent=ExtentCriteria(max_arc_length_m=8.))
  assert limited.with_exit_diameter(1.7).extent == limited.extent
  for bad in (0., -.1, float('nan'), float('inf'), 1.e-300, 1.e300):
    with pytest.raises(ValueError, match='diameter'):
      source.with_exit_diameter(bad)
    ####
  ####
####


def test_new_operating_point_selects_uniform_conditions_and_recomputes_discharge():
  source = _case(family='bell', unresolved_envelope=True)
  assert source.with_conditions() is source
  air = source.with_conditions(altitude_km=12.5, crosswind_mps=(-3., 4.))
  assert (air.geometry, air.contour, air.march) == (source.geometry, source.contour, source.march)
  assert source.ambient_temperature_K == 300. and source.wind_mps == (0., 40., 0.)
  assert air.ambient_temperature_K == 216.65
  assert air.ambient_pressure_Pa == pytest.approx(17864.84859)
  assert air.wind_mps == (0., -3., 4.) and air.wind_speed == 5.
  assert source.with_conditions(altitude_km=84.852).ambient_pressure_Pa == pytest.approx(.37338364)
  assert source.with_conditions(altitude_km=0.).ambient_pressure_Pa == 101325.
  assert air.ambient_gas == CaloricallyPerfectGas.dry_air()
  cold = air.with_conditions(ambient_temperature_K=205.)
  assert cold.ambient_pressure_Pa == air.ambient_pressure_Pa
  assert cold.ambient_temperature_K == 205. and cold.wind_mps == air.wind_mps
  low = _case().with_conditions(
    ambient_pressure_Pa=100000., total_pressure_Pa=125000., total_temperature_K=710., crosswind_mps=(0., 0.),
  )
  assert low.total_temperature_K == 710. and low.total_pressure_Pa == 125000.
  assert discharge(low).branch == 'internal-shock'
  assert solve_full_plume(low).core.route == 'subsonic'
  assert air.with_conditions(ambient_pressure_Pa=0., crosswind_mps=(0., 0.)).ambient_knudsen is None
  for invalid in (
    dict(altitude_km=-.01), dict(altitude_km=84.853), dict(altitude_km=float('nan')),
    dict(altitude_km=0., ambient_pressure_Pa=0.), dict(altitude_km=0., ambient_temperature_K=300.),
    dict(crosswind_mps=(float('inf'), 1.)), dict(ambient_pressure_Pa=0.), dict(total_temperature_K=0.),
    dict(ambient_pressure_Pa=10000., total_pressure_Pa=10000.),
  ):
    with pytest.raises(ValueError):
      source.with_conditions(**invalid)
    ####
  ####
####


@pytest.mark.parametrize('rim', [.0001, .01, .45])
def test_fixed_concentration_panels_integrate_each_requested_flux_exactly(rim):
  from exhaust_plume.models.plume.full_profile import concentration
  from exhaust_plume.models.plume.full_source import AlignedMixing, RadialMixing

  cuts = (1., .5, .1001, .1, .05, .01)
  base = _case(profile=RadialMixing(rim_fraction=rim))
  case = base.with_concentration_edges(cuts)
  assert case is case.with_concentration_edges(cuts)
  assert isinstance(case.profile, AlignedMixing)
  assert FullPlumeCase.model_validate_json(case.model_dump_json(), strict=True) == case
  critical = .5*(1+rim)
  mean = np.r_[np.linspace(0., 1., 1001), critical*np.asarray(cuts)]
  species, mass = concentration(case.profile, mean)
  assert np.all(mass >= 0.) and np.all(np.diff(species, axis=1) <= 0.)
  np.testing.assert_allclose(mass.sum(axis=1), 1., rtol=1.e-14)
  np.testing.assert_allclose((species*mass).sum(axis=1), mean, rtol=1.e-14)
  peak = np.minimum(1., mean/critical)
  ramp = np.minimum(1., (1.-mean)/(1.-critical))
  for goal in cuts:
    # Compute the part of the continuous linear ramp above the cutoff
    # directly in mass coordinates, including the pure plateau.
    low = np.clip(goal/np.maximum(peak, 1.e-30), rim, 1.)
    share = ramp*(1.-low)/(1.-rim)
    rich = species >= goal-32*np.spacing(goal)
    np.testing.assert_allclose((mass*rich).sum(axis=1), 1.-ramp+share, atol=1.e-14)
    np.testing.assert_allclose((mass*rich*species).sum(axis=1), 1.-ramp+share*.5*peak*(1.+low), atol=1.e-14)
  ####
  for invalid in ((), (-.1,), (1.1,), (float('nan'),)):
    with pytest.raises(ValueError):
      base.with_concentration_edges(invalid)
    ####
  ####
  with pytest.raises(ValueError, match='radial mixing'):
    _case().with_concentration_edges(cuts)
  ####
  for nodes in (8, 31):
    with pytest.raises(ValueError, match='even number'):
      case.with_mixing_resolution(nodes, 161)
    ####
  ####
####


def test_continuous_mixing_limits_bound_every_intermediate_radial_state():
  from exhaust_plume.models.plume.full_profile import _ramp_crossings

  rng = np.random.default_rng(1422)
  for wind in (0., 1.e-8, 25., 90., 300.):
    for _ in range(12):
      j = 10**rng.uniform(.5, 3.15)
      cp, cpa = rng.uniform(850., 2400., 2)
      thermal = rng.uniform(-190., 1500.)
      speed, tol = 10**rng.uniform(-.3, 2.5, 2)
      rim = 10**rng.uniform(-3., -.03)
      for i, stop in enumerate(_ramp_crossings(j, wind, cp, cpa, thermal, speed, tol, rim)):
        mean = np.minimum(1., np.exp(-stop)*np.r_[1.0001, 1., np.geomspace(.999999, 1.e-5, 50)])[:, None]
        vel = np.hypot(j*mean, wind*(1-mean))
        tx, ty = j*mean/vel, wind*(1-mean)/vel
        f = np.linspace(1., rim, 1001)*np.minimum(1., 2*mean/(1+rim))
        u = f*j*tx+(1-f)*wind*ty
        enthalpy = f*cp*(300.+thermal)+(1.-f)*(cpa*300.+.5*wind**2)
        temp = (enthalpy-.5*u**2)/(f*cp+(1.-f)*cpa)-300.
        worst = np.max(np.hypot(u*tx, u*ty-wind)/speed if i == 0 else abs(temp)/tol, axis=1)
        assert np.all(worst[1:] <= 1.+1.e-8)
        if stop > 0:
          assert worst[0] > 1. and worst[1] == pytest.approx(1., abs=1.e-5)
        ####
      ####
    ####
  ####
####


def test_single_occupied_panel_does_not_assign_the_plateau_to_a_diluted_ring():
  from exhaust_plume.models.plume.full_profile import concentration
  from exhaust_plume.models.plume.full_source import AlignedMixing

  profile = AlignedMixing(nodes=12, rim_fraction=.9999, concentration_edges=(.905, .50, .1, .01))
  mean = np.array([1., .99999, .99997, .99995, .98, .1])
  species, mass = concentration(profile, mean)
  np.testing.assert_allclose(mass.sum(axis=1), 1., atol=2.e-15)
  np.testing.assert_allclose((mass*species).sum(axis=1), mean, atol=2.e-15)
  assert np.all(species[:4, 0] == 1.)
  for wind in (0., 3., 50.):
    flow = solve_full_plume(_case(ratio=1., wind=wind, profile=profile))
    assert flow.audit.maximum_error < 1.e-8
  ####
####


@pytest.mark.parametrize('family, angle', [
  ('round', 0.), ('cone', 7.), ('bell', 9.5), ('wide', 6.), ('bell', 0.), ('wide', 0.),
])
def test_new_nozzle_sets_true_exit_tangent_and_resizes_without_changing_the_flow_inputs(family, angle):
  base = _case()
  original = base.model_dump()
  assert base.with_nozzle() is base
  x = base.with_nozzle(family=family, throat_area_m2=.0063, area_ratio=6.5, lip_angle_deg=angle)
  assert x.geometry.throat.area_m2 == .0063 and x.geometry.area_ratio == pytest.approx(6.5)
  assert x.lip_slope == pytest.approx(tan(radians(angle)), abs=1.e-12)
  assert x.family == family and x.case_id != base.case_id and x.geometry.geometry_id != base.geometry.geometry_id
  assert x.march == base.march and x.verification_rings == base.verification_rings
  assert x.model_dump(exclude={'geometry', 'contour', 'case_id', 'family'}) == base.model_dump(
    exclude={'geometry', 'contour', 'case_id', 'family'})
  assert FullPlumeCase.model_validate_json(x.model_dump_json(), strict=True) == x
  y = x.with_nozzle(area_ratio=11.)
  assert y.lip_slope == pytest.approx(x.lip_slope)
  assert y.geometry.throat.area_m2 == x.geometry.throat.area_m2
  assert y.geometry.area_ratio == pytest.approx(11.)
  z = y.with_nozzle(exit_diameter_m=.14, area_ratio=8.)
  assert z.geometry.exit_radius_m == pytest.approx(.07)
  assert z.geometry.throat.area_m2 == pytest.approx(pi*.07**2/8)
  assert z.lip_slope == pytest.approx(x.lip_slope)
  if x.contour is not None:
    for c in (x, y, z):
      assert c.contour.exit_radius_m == pytest.approx(c.geometry.exit_radius_m)
      assert c.contour.throat_radius_m == pytest.approx(c.geometry.throat.equivalent_radius_m)
    ####
  ####
  assert base.model_dump() == original
  # The current projected launch is insensitive to upstream contour
  # differences at fixed area and terminal slope.
  cone = base.with_nozzle(family='cone' if angle else 'round', area_ratio=6.5, throat_area_m2=.0063, lip_angle_deg=angle)
  assert design_exit(cone).mach == pytest.approx(design_exit(x).mach, rel=1.e-11)
  for c in (x, y):
    jet = solve_full_plume(c.with_conditions(ambient_pressure_Pa=1.e6))
    assert jet.audit.maximum_error < 1.e-7 and jet.end_m > 0
    assert jet.core.source.mass_flow_kgps == pytest.approx(design_exit(c).mass_flow_rate_kgps)
  ####
####


def test_converging_opening_and_two_dimensions_infer_area_ratio_and_reject_contradictions():
  base = _case(family='bell')
  width = .11
  area = pi*(width/2.)**2
  opening = base.with_nozzle(throat_area_m2=area, exit_diameter_m=width)
  assert isinstance(opening.geometry, ConvergentNozzle)
  assert opening.contour is None and opening.family == 'round'
  assert isinstance(design_exit(opening), SonicExit)
  again = opening.with_nozzle(area_ratio=1.25, lip_angle_deg=3.)
  assert again.family == 'cone' and again.lip_slope == pytest.approx(tan(radians(3.)))
  assert again.geometry.area_ratio == pytest.approx(1.25)
  assert base.with_nozzle(throat_area_m2=area/3, exit_diameter_m=width).geometry.area_ratio == pytest.approx(3.)
  for kwargs in (
    {'throat_area_m2': area, 'exit_diameter_m': width, 'area_ratio': 2.},
    {'throat_area_m2': area*2, 'exit_diameter_m': width}, {'area_ratio': .999}, {'area_ratio': float('nan')},
    {'throat_area_m2': 0.}, {'family': 'unknown'}, {'family': 'cone', 'lip_angle_deg': 0.},
    {'family': 'round', 'lip_angle_deg': 10.}, {'lip_angle_deg': 90.}, {'lip_angle_deg': -1.},
    {'family': 'cone', 'area_ratio': 1.}, {'family': 'bell', 'area_ratio': 1.},
  ):
    with pytest.raises(ValueError):
      opening.with_nozzle(**kwargs)
    ####
  ####
####


@pytest.mark.parametrize(('family', 'ratio', 'settings'), [
  ('round', 1., {}), ('round', 1.2, {}), ('round', .85, {}), ('cone', 1.2, {}), ('bell', .85, {}),
  ('round', .25, {}), ('round', 1.2, {'max_steps': 1}), ('round', 1.2, {'max_cells': 3}),
  ('round', 1.2, {'max_axial_distance_m': 1.6}), ('round', 1.2, {'max_steps': 870}),
])
def test_interval_verification_matches_all_at_once_including_stopped_sections(family, ratio, settings):
  from exhaust_plume.models.plume.full_core import _GridLaunch, _grid, _verify_blocks, _verify_grid
  from exhaust_plume.models.shock_train.annular import annular_march

  case = _case(family=family, ratio=ratio)
  source = discharge(case)
  exit_state, angle, pressure = source.design, source.lip_slope, case.ambient_pressure_Pa
  assert not isinstance(exit_state, SonicExit)
  march = case.march.model_copy(update=settings)
  run = solve_annular_train(exit_state, pressure, march, pressure_match_rtol=1.e-10, exit_lip_slope=angle)
  evidence = _verify_grid(_GridLaunch(exit_state, pressure, march, angle))
  assert evidence == _grid(run)
  for rows in (17, 128, 2048):
    assert _verify_blocks(_GridLaunch(exit_state, pressure, march, angle), rows) == evidence
  ####

  reference = annular_march(exit_state, pressure, march, pressure_match_rtol=1.e-10, exit_lip_slope=angle)
  end, count = 0, 0
  for s, fluxes, cells in reference.audited_intervals():
    assert len(cells) <= 1
    rows = slice(end, end+len(s.x_m))
    for name, field in vars(s).items():
      assert np.array_equal(field, getattr(run.sections, name)[rows])
    ####
    for name in ('mass_flow_kgps', 'axial_thrust_N', 'energy_flow_W'):
      assert np.array_equal(getattr(fluxes, name), getattr(run.fluxes, name)[rows])
    ####
    end += len(s.x_m)-1
    for cell in cells:
      full = run.cells[count]
      assert end == full.end_station
      assert cell.peak_departure_ratio == full.peak_departure_ratio
      assert cell.outlet_total_pressure_Pa == full.outlet_total_pressure_Pa
      count += 1
    ####
  ####
  assert end == len(run.sections.x_m)-1 and count == len(run.cells)
####


def test_large_verification_grid_audits_every_disk_without_storing_the_history(monkeypatch):
  from exhaust_plume.models.plume import full_core
  from exhaust_plume.models.shock_train import annular

  case = _case(family='cone')
  settings = case.march.model_copy(update={'rings': 1024, 'max_steps': 260})
  source = discharge(case.model_copy(update={'march': settings}))
  assert not isinstance(source.design, SonicExit)
  grid = full_core._GridLaunch(source.design, case.ambient_pressure_Pa, settings, source.lip_slope)
  audit = annular.audit_annular_fluxes
  blocks = []

  def checked(sections, *args, **kwargs):
    blocks.append(len(sections.x_m))
    return audit(sections, *args, **kwargs)
  ####

  def unexpected():
    raise AssertionError('Verification retained a full raw history')
  ####

  monkeypatch.setattr(annular, 'BytesIO', unexpected)
  monkeypatch.setattr(annular, 'audit_annular_fluxes', checked)
  evidence = full_core._verify_grid(grid)
  assert blocks == [128, 128, 5]
  assert evidence.maximum_flux_error < 1.e-10 and evidence.minimum_axial_mach > 1.
  assert evidence.stop == 'step-limit' and evidence.reference_decay_m is None and evidence.cells == 0
####
