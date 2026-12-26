"""Physical section balances across complete cells, with and without turning."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.products._visual_full import export_full
from exhaust_plume.products.full_regions import FullPlumeCase, solve_full_plume
from exhaust_plume.products.plume_cells import cell_balances


def _case(**changes):
  path = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'
  cfg = json.loads(path.read_text(encoding='utf-8'))
  cfg['march']['rings'] = 16
  cfg['verification_rings'] = []
  cfg.update(changes)
  return FullPlumeCase.model_validate_json(json.dumps(cfg), strict=True)
####


@pytest.mark.parametrize('wind', [(0., 0., 0.), (0., -30., 40.), (0., 50., 0.)])
@pytest.mark.parametrize('profile', ['radial', 'uniform', 'aligned'])
def test_adjacent_faces_include_air_momentum_and_transfer_every_bit_of_exhaust(wind, profile):
  cfg = _case(wind_mps=wind)
  if profile == 'uniform':
    cfg = cfg.model_copy(update={'profile': None})
  elif profile == 'aligned':
    cfg = cfg.with_concentration_edges((.5, .1, .05, .01))
  ####
  flow = solve_full_plume(cfg)
  checks = cell_balances(flow)
  assert len(checks) == flow.completed_cells > 1
  source = flow.core.source
  last = checks[-1]['outlet']
  speed = cfg.wind_speed
  assert checks[0]['inlet']['core_mass_flow_kgps'] == pytest.approx(source.mass_flow_kgps)
  assert checks[0]['inlet']['layer_mass_flow_kgps'] == 0.
  assert last['arc_m'] == flow.shock_end_m and last['core_mass_flow_kgps'] == 0.
  assert last['outer_diameter_m'] > last['core_diameter_m'] == 0.
  assert last['layer_mass_flow_kgps'] == last['mass_flow_kgps']
  assert sum(c['added_air_kgps'] for c in checks) == pytest.approx(last['entrained_kgps'])
  assert [r['weak_count'] for r in checks[-2:]] == [1, 2]
  for i, row in enumerate(checks):
    face = row['outlet']
    if i:
      assert row['inlet'] == checks[i-1]['outlet']
    ####
    imported = face['entrained_kgps']
    momentum = np.array([source.thrust_N, 0., 0.])+imported*np.array(wind)
    energy = source.energy_W+imported*(cfg.ambient_gas.specific_heat_pressure_JpkgK*cfg.ambient_temperature_K+.5*speed**2)
    assert face['exhaust_flow_kgps'] == pytest.approx(source.mass_flow_kgps, rel=1.e-12)
    assert face['mass_flow_kgps'] == pytest.approx(source.mass_flow_kgps+imported, rel=1.e-12)
    assert face['net_momentum_N'] == pytest.approx(momentum, rel=1.e-12)
    assert face['energy_flow_W'] == pytest.approx(energy, rel=1.e-12)
    assert row['reference_inlet_total_pressure_Pa'] >= row['reference_outlet_total_pressure_Pa']*(1.-1.e-7)
    assert max(v for k, v in row.items() if k.startswith('relative_')) < 1.e-11
  ####
####


def test_balances_detect_bad_station_indices_missing_layers_and_energy_errors():
  flow = solve_full_plume(_case())
  steps = flow.core.cells
  broken = (steps[0], replace(steps[1], start_station=steps[1].start_station+1), *steps[2:])
  with pytest.raises(ValueError, match='handoff'):
    cell_balances(replace(flow, core=replace(flow.core, cells=broken)))
  ####
  with pytest.raises(ValueError, match='Missing mixed rings'):
    cell_balances(replace(flow, profile=None))
  ####
  field = flow.profile
  assert field is not None
  hot = field.temperature_K.copy()
  hot[steps[0].end_station, :] *= 1.05
  with pytest.raises(ValueError, match='balance failed'):
    cell_balances(replace(flow, profile=replace(field, temperature_K=hot)))
  ####
####


def test_partial_balance_is_limited_to_retained_cells_and_open_windows_have_none(tmp_path):
  cfg = _case()
  case = cfg.model_copy(update={'march': cfg.march.model_copy(update={'max_cells': 2})})
  flow = solve_full_plume(case)
  rows = cell_balances(flow)
  assert len(rows) == 2 and flow.end_m is None and flow.shock_end_m is None
  assert rows[-1]['outlet']['core_mass_flow_kgps'] > 0.
  assert not cell_balances(solve_full_plume(_case(ambient_pressure_Pa=0., wind_mps=(0., 0., 0.))))
  assert not cell_balances(solve_full_plume(_case(ambient_pressure_Pa=1.e6, wind_mps=(0., 0., 0.))))
  source = tmp_path/'case.json'
  source.write_text(case.model_dump_json())
  export_full(source, tmp_path/'out', preview=False, segments=12)
  report = json.loads((tmp_path/'out/visual_full.json').read_bytes())
  assert report['cell_balances'] == rows
  assert report['shock_end_m'] is None and report['plume_end_m'] is None
####
