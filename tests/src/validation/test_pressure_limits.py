"""Primary pressure grid coverage, last accepted states and independent turn checks."""

from collections import Counter
import csv
import json
from math import atan2, cos, degrees, hypot, radians, sin

import pytest

from exhaust_plume.contracts import canonical_digest
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_pressure_limits import (
  DECAY, LIMIT, OUTPUT, PAGE, STANDARD, TRIALS, _assess, _batch, jobs, planar_lip, trial_case,
)


def test_planar_lip_recovers_isentropic_expansion_and_a_known_compression():
  # Turn from Mach 2 to 3 with gamma 1.4. Values at both ends of
  # the expansion can also be read from the Prandtl-Meyer table.
  fan = planar_lip(2., 1.4, (2.8/1.8)**3.5, 5.)
  assert fan['lip_wave'] == 'expansion' and fan['lip_mach'] == pytest.approx(3.)
  assert fan['lip_turn_deg'] == pytest.approx(49.757347-26.379761, abs=2.e-6)
  assert fan['lip_result_deg'] == pytest.approx(5.+fan['lip_turn_deg'])
  assert fan['lip_axial_mach'] == pytest.approx(3*cos(radians(fan['lip_result_deg'])))
  # Independent normal/tangent velocity decomposition for a known
  # 30-degree shock. Compare downstream velocity and sound speed.
  g, m, beta = 1.4, 3., radians(30.)
  normal = m*sin(beta)
  jump = 1.+2*g/(g+1)*(normal**2-1)
  density = (g+1)*normal**2/(2+(g-1)*normal**2)
  turn = beta-atan2(normal/density, m*cos(beta))
  wave = planar_lip(m, g, 1./jump, 7.5)
  assert wave['lip_wave'] == 'weak-shock' and wave['lip_axial_supersonic']
  assert wave['lip_turn_deg'] == pytest.approx(-degrees(turn))
  assert wave['lip_mach'] == pytest.approx(hypot(normal/density, m*cos(beta))*(density/jump)**.5)
  assert wave['lip_result_deg'] == pytest.approx(7.5-degrees(turn))
####


def test_planar_lip_keeps_limits_and_never_creates_a_shock_above_the_normal_jump():
  same = planar_lip(2., 1.4, 1., 0.)
  assert same['lip_wave'] == 'matched' and same['lip_axial_mach'] == 2.
  normal = planar_lip(2., 1.4, 1./4.5, 0.)
  assert normal['lip_wave'] == 'strong-shock' and normal['lip_axial_supersonic'] is False
  beyond = planar_lip(2., 1.4, 1./5., 0.)
  assert beyond['lip_wave'] == 'unavailable' and beyond['lip_axial_mach'] is None
  with pytest.raises(ValueError):
    planar_lip(1., 1.4, 0., 0.)
  ####
####


@pytest.mark.parametrize('original, controls, decision', [
  ([DECAY]*5, [DECAY, DECAY], 'all-decay'),
  ([DECAY]*5, [LIMIT, DECAY], 'additional-stop'),
  ([LIMIT]*5, [DECAY, LIMIT], 'additional-decay'),
  ([LIMIT]*5, [LIMIT, LIMIT], 'axial-limit'),
  ([DECAY]*4+[LIMIT], [LIMIT, LIMIT], 'grid-split'),
  (['nonphysical-state']+[LIMIT]*4, [LIMIT, LIMIT], 'other-stop'),
])
def test_numerical_stops_do_not_count_as_pressure_decay(original, controls, decision):
  ref = {f'stop_{i}': s for i, s in zip(STANDARD, original, strict=True)}
  out = _assess(ref, [dict(stop=s) for s in [original[-1], *controls]])
  assert out['decision'] == decision
  assert out['decay_grids'] == (original+controls).count(DECAY)
  assert out['step_changes_stop'] == (original[-1] != controls[0])
  assert out['rings_change_stop'] == (original[-1] != controls[1])
####


def test_early_guard_snapshot_matches_all_three_independent_restarts():
  case, ref = next(item for group in jobs() for item in group if item[1]['source_id'] == 'geometry-1-pressure-2')
  checks = _batch([(case, ref)])
  assert len(checks) == len(TRIALS)
  for trial, (rings, divisor) in zip(checks, TRIALS, strict=True):
    assert trial['stop'] == LIMIT and trial['reference_decay_m'] is None and trial['cells'] == 0
    assert trial['trial_digest_sha256'] == canonical_digest(trial_case(case, rings, divisor))
    assert 1.001 < trial['final_min_axial_mach'] < 1.002
    assert trial['final_ring_mach'] >= trial['final_min_axial_mach']
    assert trial['final_ring_from_axis'] <= 3 and trial['final_outer_r_over_R'] < .05
    assert trial['flux_error_bound'] < 1.e-9
  ####
  assert checks[1]['accepted_steps'] == pytest.approx(2*checks[0]['accepted_steps'], rel=.01)
####


def test_pressure_map_covers_every_marched_source_and_wind_once():
  raw = PAGE.read_text(encoding='utf-8').split('<script id="sources" type="application/json">', 1)[1].split('</script>', 1)[0]
  data = json.loads(raw)
  with (COVERAGE/'full_plumes_v1.csv').open(encoding='utf-8') as stream:
    primary = {r['case_id']: r for r in csv.DictReader(stream) if r['stop_192']}
  ####
  with OUTPUT.open(encoding='utf-8') as stream:
    rows = list(csv.DictReader(stream))
  ####
  assert len(data) == 556 and len(rows) == 3*len(data) and len(primary) == 1208
  assert len({(d['family'], d['ar'], d['gamma'], d['angle']) for d in data}) == 26
  assert sum(d['lip_axial_supersonic'] is False for d in data) == 28
  assert Counter(d['decision'] for d in data) == {
    'all-decay': 209, 'axial-limit': 197, 'grid-split': 134, 'additional-stop': 15, 'other-stop': 1,
  }
  assert sum(d['step_changes_stop'] for d in data) == 2
  assert sum(d['rings_change_stop'] for d in data) == 15
  for d in data:
    assert d['primary'] == primary[d['key']+'-still']['train_status']
    for key, wind in d['cases']:
      case = primary.pop(key)
      assert float(case['crosswind_mps']) == wind and case['source_id'] == d['key']
      assert [r['stop'] for r in d['original']] == [case[f'stop_{i}'] for i in STANDARD]
    ####
    assert d['decay_grids'] == sum(r['stop'] == DECAY for r in d['original']+d['checks'][1:])
    assert len(d['checks']) == 3
    for r in d['checks']:
      assert 1 <= r['final_ring_from_axis'] <= r['rings']
      assert 0. <= r['final_inner_r_over_R'] < r['final_outer_r_over_R'] <= 1.
      assert r['primary_status'] == d['primary'] and r['source_id'] == d['key']
      assert r['flux_error_bound'] < 1.e-7 and r['minimum_temperature_K'] > 0.
      assert (r['reference_decay_m'] is not None) == (r['stop'] == DECAY)
    ####
  ####
  assert not primary
  for row, check in zip(rows, (q for d in data for q in d['checks']), strict=True):
    assert all(str(row[k]) == ('' if v is None else str(v)) for k, v in check.items())
  ####
####
