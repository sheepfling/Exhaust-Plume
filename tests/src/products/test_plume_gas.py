"""Check mixed gas quantities independently from the native SI fields."""

from __future__ import annotations

import csv
from dataclasses import replace
import json
from math import hypot, sqrt
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.products._visual_full import export_full, full_record
from exhaust_plume.products.full_regions import FullPlumeCase, sample_sr, solve_full_plume
from exhaust_plume.products.plume_gas import audit_gas, point_gas, region_gas, stream_basis
from exhaust_plume.products.plume_inventory import spatial_inventory
from exhaust_plume.util.physical_constants import R_GAS_CONSTANT


def _case(**changes):
  path = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'
  config = json.loads(path.read_text())
  config['march']['rings'] = 16
  config['verification_rings'] = []
  config['gas'].update(gamma=1.31, molar_mass_kg_per_mol=.023,
                       species_mass_fractions=[dict(species='a', mass_fraction=.4), dict(species='b', mass_fraction=.6)])
  config['ambient_gas'].update(gamma=1.4, molar_mass_kg_per_mol=.029,
                               species_mass_fractions=[dict(species='b', mass_fraction=.1), dict(species='c', mass_fraction=.9)])
  config.update(changes)
  return FullPlumeCase.model_validate_json(json.dumps(config), strict=True)
####


@pytest.mark.parametrize('changes', [
  {}, {'profile': None}, {'wind_mps': (0., -30., 40.)}, {'wind_mps': (0., 0., 0.)},
  {'ambient_pressure_Pa': 1.e6, 'wind_mps': (0., 1., 0.)},
  {'wind_mps': (0., 0., 0.), 'ambient_pressure_Pa': 0.},
  {'ambient_pressure_Pa': .01, 'extent': {'free_profile': 'angular'},
   'gas': {'gamma': 1.35, 'molar_mass_kg_per_mol': .023,
           'species_mass_fractions': [{'species': 'a', 'mass_fraction': .4}, {'species': 'b', 'mass_fraction': .6}]}},
  {'geometry': {'family': 'circular-convergent', 'throat': {'area_m2': .01}}},
])
def test_streams_follow_the_exact_sampled_owner_and_close_at_every_section(changes):
  case = _case(**changes)
  flow = solve_full_plume(case)
  report = audit_gas(flow)
  assert report['occupied_states'] == full_record(flow)['region_count']
  assert max(report[k] for k in ('relative_pressure', 'absolute_mach', 'relative_total_enthalpy')) < 1.e-10
  s = flow.sections
  for i in (0, len(s.arc_m)//2, len(s.arc_m)-1):
    for r in (0., s.core_radius_m[i], s.radius_m[i]):
      state = sample_sr(flow, s.arc_m[i], r)
      f = state.exhaust_mass_fraction
      data = point_gas(case, state)
      g = case.gas.gamma
      cp = R_GAS_CONSTANT*(f*g/(g-1.)/.023 + (1-f)*1.4/.4/.029)
      r_mix = R_GAS_CONSTANT*(f/.023+(1-f)/.029)
      assert data['specific_heat_pressure_JpkgK'] == pytest.approx(cp)
      assert data['gamma'] == pytest.approx(cp/(cp-r_mix))
      assert data['molar_mass_kg_per_mol'] == pytest.approx(1/(f/.023+(1-f)/.029))
      assert data['species_mass_fractions'] == pytest.approx({'a': .4*f, 'b': .6*f+.1*(1-f), 'c': .9*(1-f)})
      assert data['unnamed_mass_fraction'] == 0.
      assert data['speed_of_sound_mps'] == pytest.approx(sqrt(data['gamma']*state.pressure_Pa/state.density_kgpm3))
      speed = hypot(state.streamwise_velocity_mps, state.radial_velocity_mps)
      assert data['static_enthalpy_Jpkg'] == pytest.approx(state.temperature_K*cp)
      assert data['total_temperature_K'] == pytest.approx(state.temperature_K+.5*speed**2/cp)
    ####
  ####
####


@pytest.mark.parametrize('rings', [16, 64, 128])
def test_fan_collapsing_at_the_lip_does_not_create_a_finite_angular_region(rings):
  case = _case(ambient_pressure_Pa=.01, extent={'free_profile': 'angular'})
  case = case.model_copy(update={'march': case.march.model_copy(update={'rings': rings})})
  with pytest.raises(ValueError, match='No positive angular expansion window'):
    solve_full_plume(case)
  ####
####


def test_region_energy_and_species_match_independent_nested_annular_integrals():
  case = _case(wind_mps=(0., -30., 40.)).with_concentration_edges((.5, .1, .05, .01))
  flow = solve_full_plume(case)
  inv = spatial_inventory(flow, include_gas=True)
  s, t = flow.core.sections, flow.profile
  assert s is not None and t is not None
  gas, air = case.gas, case.ambient_gas
  for region in inv.regions:
    if region['part'] not in ('retained', 'minimum', 'band'):
      continue
    ####
    lo = region.get('minimum', 0.)
    hi = region.get('below') or 2.
    # Independent native annulus sum, using cv for internal energy.
    f = t.exhaust_fraction
    included = (f >= lo-1.e-15) & (f < hi-1.e-15)
    pure = inv.core_volume_m3*s.density_kgpm3*(hi > 1.)
    layer = inv.layer_volume_m3*t.density_kgpm3*included
    mass = float(pure.sum()+(layer*f).sum())
    other = float((layer*(1.-f)).sum())
    thermal = f*gas.specific_heat_volume_JpkgK+(1-f)*air.specific_heat_volume_JpkgK
    u = (layer*(thermal*t.temperature_K+.5*t.velocity_mps**2)).sum()
    u += (pure*(gas.specific_heat_volume_JpkgK*s.static_temperature_K
                +.5*(s.axial_velocity_mps**2+s.radial_velocity_mps**2))).sum()
    value = region['gas']
    assert value['internal_plus_kinetic_energy_J'] == pytest.approx(u, rel=1.e-10)
    assert value['ambient_mass_kg'] == pytest.approx(other)
    assert value['species_mass_kg'] == pytest.approx({'a': .4*mass, 'b': .6*mass+.1*other, 'c': .9*other})
    assert value['unnamed_mass_kg'] == 0.
    assert value['total_enthalpy_J'] == pytest.approx(u+region['volume_m3']*region['fields']['pressure_Pa'][1])
  ####
  for part in ('core', 'layer', 'band', 'retained'):
    assert any(r['part'] == part for r in inv.regions)
  ####
  for key in ('total_enthalpy_J', 'internal_plus_kinetic_energy_J'):
    totals = [sum(p['gas'][key] for p in inv.regions if p['part'] in group)
              for group in (('retained',), ('core', 'layer'), ('band',))]
    np.testing.assert_allclose(totals, totals[0], rtol=1.e-10)
  ####
####


def test_empty_species_lists_preserve_unknown_mass_and_do_not_assign_air():
  case = _case()
  case = case.model_copy(update={'gas': case.gas.model_copy(update={'species_mass_fractions': ()})})
  flow = solve_full_plume(case)
  basis = stream_basis(case)
  assert basis['unnamed_mass_fraction'] == [1., 0.]
  assert basis['species'] == ['b', 'c']
  for part in spatial_inventory(flow).regions:
    gas = region_gas(case, part)
    assert gas['unnamed_mass_kg'] == part['exhaust_mass_kg']
    assert sum(gas['species_mass_kg'].values()) == pytest.approx(part['gas_mass_kg']-part['exhaust_mass_kg'])
  ####
  sample = sample_sr(flow, 0., 0.)
  assert point_gas(case, sample)['unnamed_mass_fraction'] == 1.
  with pytest.raises(ValueError, match='disagrees'):
    point_gas(case, replace(sample, pressure_Pa=1.1*sample.pressure_Pa))
  ####
  with pytest.raises(ValueError, match='stream masses'):
    region_gas(case, dict(part, exhaust_mass_kg=2.*part['gas_mass_kg']))
  ####
  with pytest.raises(ValueError, match='consistency'):
    audit_gas(replace(flow, case=case.model_copy(update={'total_temperature_K': 900.})))
  ####
####


def test_gas_export_uses_named_json_fields_and_pickle_free_stream_coefficients(tmp_path):
  case = _case()
  path = tmp_path/'sample.json'
  path.write_text(case.model_dump_json())
  out = tmp_path/'results'
  export_full(path, out, sample_sr_point=(0., 0.), channel='mach', preview=True)
  report = json.loads((out/'visual_full.json').read_text())
  assert report['sample']['gas']['species_mass_fractions'] == {'a': .4, 'b': .6, 'c': 0.}
  assert report['gas_audit']['occupied_states'] == report['region_count']
  with (out/'visual_full_regions.csv').open(newline='') as file:
    for part, row in zip(report['inventory'], csv.DictReader(file), strict=True):
      assert part['gas']['species_mass_kg'] == json.loads(row['species_mass_kg'])
      assert part['gas']['total_enthalpy_J'] == float(row['total_enthalpy_J'])
    ####
  ####
  with np.load(out/'visual_full.npz', allow_pickle=False) as arrays:
    basis = report['gas_basis']
    for key in basis:
      assert arrays['gas_'+key].tolist() == basis[key]
    ####
    assert arrays['gas_streams'].tolist() == ['exhaust', 'ambient']
    np.testing.assert_allclose(arrays['gas_species_mass_fractions'], [[.4, .6, 0.], [0., .1, .9]])
  ####
####
