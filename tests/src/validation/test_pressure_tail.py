"""Long controls retain shock phases and budget stops with a bounded gas buffer."""

from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

from exhaust_plume.models.plume.full_source import FullPlumeCase, design_exit, discharge
from exhaust_plume.models.shock_train import mixed
from scripts import validate_pressure_tail as study


def _case(handoff):
  base = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'
  c = FullPlumeCase.model_validate_json(base.read_bytes()).with_nozzle(family='round', area_ratio=1.2750217)
  c = c.model_copy(update={'verification_rings': (), 'march': c.march.model_copy(update={'rings': 12})})
  return c.with_conditions(ambient_pressure_Pa=design_exit(c).static_pressure_Pa/.677,
                           crosswind_mps=(0., 0.)).with_mixed_start(handoff)
####


@pytest.mark.parametrize('handoff,rows', [(1., 7), (2., 4096)])
def test_streamed_intervals_reproduce_all_shared_stations_and_weak_counts(handoff, rows):
  cfg = _case(handoff)
  source = discharge(cfg)
  reference, _ = mixed.solve_mixed_train(source.design, cfg.ambient_pressure_Pa, cfg.march)
  seen = []
  run = study.stream(cfg, rows=rows, observer=seen.append)
  assert run['stop'] == reference.stop.value == 'pressure-oscillation-decayed'
  assert run['stations'] == len(reference.sections.x_m)
  assert run['rejected_steps'] == reference.rejected_steps
  assert run['maximum_flux_error'] <= 1.e-8
  assert run['completed_cycles'] == len(reference.cells) == len(seen)
  assert [r['weak_count'] for r in seen][-3:] == [0, 1, 2]
  if handoff == 2.:
    assert seen[0]['reference_end_D'] < handoff
  ####
  for r, c in zip(run['cycles'], reference.cells, strict=True):
    assert (r['index'], r['end_station'], r['weak_count']) == (c.index, c.end_station, c.weak_count)
    assert r['reference_end_D'] == pytest.approx(c.end_x_m/source.diameter_m)
    assert r['peak'] == pytest.approx(c.peak_departure_ratio)
    assert r['outlet_total_Pa'] == pytest.approx(c.outlet_total_pressure_Pa)
    assert r['outlet_mass_kgps'] == pytest.approx(c.outlet_mass_flow_kgps)
    assert r['outlet_thrust_N'] == pytest.approx(c.outlet_axial_thrust_N)
    assert r['outlet_energy_W'] == pytest.approx(c.outlet_energy_flow_W)
  ####
####


def test_an_incomplete_cycle_at_a_step_limit_retains_its_last_station():
  case = _case(1.)
  count = study.stream(case)['cycles'][0]['end_station']
  for steps in (count-1, count, count+1):
    cfg = case.model_copy(update={'march': case.march.model_copy(update={'max_steps': steps})})
    run = study.stream(cfg, rows=2)
    assert run['stop'] == 'step-limit' and run['stations'] == steps+1
    assert run['completed_cycles'] == int(steps >= count)
  ####
  with pytest.raises(ValueError, match='history ends inside'):
    study.stream(case.model_copy(update={'march': case.march.model_copy(update={'max_steps': 1})}))
  ####
  with pytest.raises(ValueError, match='single unmatched'):
    study.stream(case, rows=0)
  ####
####


def test_extending_a_pressure_field_cannot_erase_an_earlier_violation_or_change_the_inlet():
  old = dict(iterations=1000, minimum_outgoing_axial_mach=1.9, stationary_residual=2.e-9,
             local_enthalpy_error=8.e-16, minimum_axial_mach=1.4,
             maximum_flux_error=7.e-12, local_stagnation_excess=1.e-4)
  more = dict(old, minimum_axial_mach=1.3, maximum_flux_error=8.e-12, local_stagnation_excess=2.e-4)
  study._check_prefix(old, old, same_end=True)
  study._check_prefix(more, old, same_end=False)
  with pytest.raises(ValueError, match='diagnostic'):
    study._check_prefix(more, old, same_end=True)
  ####
  for key, value in (('iterations', 999), ('minimum_outgoing_axial_mach', 2.),
                     ('stationary_residual', 1.e-9), ('minimum_axial_mach', 1.5),
                     ('maximum_flux_error', 1.e-12), ('local_stagnation_excess', 0.),
                     ('local_enthalpy_error', float('nan'))):
    with pytest.raises(ValueError):
      study._check_prefix({**more, key: value}, old, same_end=False)
    ####
  ####
####


def test_outlet_changes_precede_rounding_and_exclude_the_inlet():
  a = dict(outlet_mass_kgps=2., outlet_thrust_N=8., outlet_energy_W=16.)
  b = dict(a, outlet_mass_kgps=1.75, outlet_thrust_N=9.)
  c = dict(a, outlet_energy_W=20.)
  assert list(study._cycle_changes([a, b, c])) == [
    dict(mass_change=None, thrust_change=None, energy_change=None),
    dict(mass_change=.125, thrust_change=.125, energy_change=0.),
    dict(mass_change=.125, thrust_change=.125, energy_change=.25),
  ]
  for bad in ([], [dict(a, outlet_energy_W=-1.)], [a, dict(b, outlet_mass_kgps=float('nan'))]):
    with pytest.raises(ValueError):
      list(study._cycle_changes(bad))
    ####
  ####
####


def test_registered_tail_matches_the_stored_controls_and_reports_any_later_weak_cycles():
  data = json.loads(study.SUMMARY.read_bytes())
  assert data['production_claim_allowed'] is False
  assert data['protocol_sha256'] == sha256(study.PROTOCOL.read_bytes()).hexdigest()
  assert data['comparison_sha256'] == sha256(study.control.COMPARISON.read_bytes()).hexdigest()
  assert data['histories_sha256'] == sha256(study.CYCLES.read_bytes()).hexdigest()
  controls = json.loads(study.control.COMPARISON.read_bytes())['pairs']
  with study.CYCLES.open(encoding='utf-8') as f:
    rows = list(csv.DictReader(f))
  ####
  spec = study.specification()
  assert len(rows) == sum(v['completed_cycles'] for v in data['runs'])
  for job, item, pair in zip(study.jobs(spec), data['runs'], controls, strict=True):
    old = pair['extended']
    assert item['input_sha256'] == study.canonical_digest(job[-1])
    assert item['earlier_cycles'] == len(old['cycles'])
    assert item['maximum_flux_error'] <= job[2]['controls']['flux_limit']
    assert item['stations'] >= old['stations']
    assert item['production_allowed'] == 'no'
    assert bool(item['decay_D']) == (item['stop'] == 'pressure-oscillation-decayed' and not item['caution'])
    history = [row for row in rows if int(row['rings']) == item['rings']]
    assert len(history) == item['completed_cycles']
    for key in ('mass_change', 'thrust_change', 'energy_change'):
      assert history[0][key] == ''
      assert all(float(r[key]) >= 0. for r in history[1:])
      assert max((float(r[key]) for r in history[1:]), default=None) == item['max_'+key]
    ####
    previous = weak = 0
    for i, r in enumerate(history, 1):
      assert int(r['index']) == i and r['production_allowed'] == 'no'
      assert previous < int(r['end_station']) < item['stations']
      previous = int(r['end_station'])
      peak = max(abs(float(r[k])-1.) for k in ('minimum_p_over_pa', 'maximum_p_over_pa'))
      assert peak == pytest.approx(float(r['peak']), abs=1.e-7)
      weak = weak+1 if float(r['peak']) <= .01 else 0
      assert weak == int(r['weak_count'])
      if i <= item['earlier_cycles']:
        for k in ('peak', 'end_station', 'reference_end_D', 'path_D', 'outlet_total_Pa'):
          assert float(r[k]) == pytest.approx(old['cycles'][i-1][k])
        ####
      ####
    ####
    assert (weak == 2) == (item['stop'] == 'pressure-oscillation-decayed')
    if item['decay_D']:
      assert item['decay_D'] == pytest.approx(float(history[-1]['path_D']))
    ####
  ####
####
