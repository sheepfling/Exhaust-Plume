"""Recompute the cold-jet dimensionless rates and audit their measured support."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from math import pi, sqrt

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import validate_zaman_jets as jets
from scripts.coverage_resolution import LEVELS
from scripts.digitize_zaman_jets import OBSERVED, PROTOCOL, extract


def test_every_marker_is_traceable_and_every_grid_uses_the_same_pressure_launch(tmp_path):
  study = json.loads(jets.RESULT.read_bytes())
  spec = json.loads(PROTOCOL.read_bytes())
  raw = extract(spec)
  assert raw == OBSERVED.read_text(encoding='utf-8')
  assert study['protocol_sha256'] == sha256(PROTOCOL.read_bytes()).hexdigest()
  assert study['observations_sha256'] == sha256(raw.encode()).hexdigest()
  assert list(csv.DictReader(StringIO(raw))) == study['observations']
  assert jets.render(study) == jets.PAGE.read_text(encoding='utf-8')
  observations = {r['id']: r for r in study['observations']}
  assert len(observations) == 51
  assert Counter(r['observable'] for r in observations.values()) == dict(K=15, C=16, flow_ratio=20)
  assert Counter(r['route'] for r in study['studies']) == dict(subsonic=14, bulk=19, train=4)
  counts = Counter()
  for run in study['studies']:
    assert len(run['pressure_checks']) == (7 if run['discharge'] == 'supersonic' else 0)
    c = FullPlumeCase.model_validate_json(json.dumps(run['source']), strict=True)
    assert c == jets.launch(spec['model'], run['nozzle'], run['mach_j'], .06)
    source = discharge(c)
    d = .0127 if run['nozzle'] == 'convergent' else .0254
    assert run['exit_diameter_m'] == pytest.approx(d)
    assert c.total_pressure_Pa/c.ambient_pressure_Pa == pytest.approx((1.+.2*run['mach_j']**2)**3.5)
    assert [t['shear'] for t in run['trials']] == [.06, .07, .075, .105]
    lengths = []
    for trial in run['trials']:
      case = jets.launch(spec['model'], run['nozzle'], run['mach_j'], trial['shear'])
      assert discharge(case) == source
      assert [g['nodes'] for g in trial['grids']] == [32, 64, 128]
      assert [g['tail_stations'] for g in trial['grids']] == [161, 641, 1281]
      for g in trial['grids']:
        cfg = case.with_mixing_resolution(g['nodes'], g['tail_stations']).with_concentration_edges(LEVELS[1:])
        assert canonical_digest(cfg) == g['input_digest_sha256']
        assert g['flux_error_bound'] <= 1.e-7 and 0. < g['path_10_D'] < g['path_D']
        assert 0. < g['width_10_D'] < g['width_D']
        for key in ('K', 'C'):
          assert g['direct'][key] == pytest.approx(trial['rates'][key], rel=1.e-6)
        ####
        for value in g['probes'].values():
          assert 0. < value['upstream'] < value['measured_cut'] < value['downstream']
          assert 0. <= value['whole']/value['measured_cut']-1. < .0009
        ####
      ####
      lengths.append(trial['grids'][-1]['path_10_D'])
      for entry in trial['comparisons']:
        name = entry['id']
        obs = observations[name]
        assert float(obs['Mach_j']) == run['mach_j'] and obs['nozzle'] == run['nozzle']
        assert entry['observed'] == float(obs['observed']) and entry['observable'] == obs['observable']
        assert entry['low'] <= entry['error'] <= entry['high']
        assert entry['error'] == pytest.approx(entry['prediction']-entry['observed'], abs=1.e-7)
        assert (len(entry['branches']) > 1) == (name == '6a-02')
        counts[name, trial['shear']] += 1
      ####
    ####
    assert lengths == sorted(lengths, reverse=True)
  ####
  assert len(counts) == 204 and set(counts.values()) == {1}
  fake = tmp_path/'unrelated.pdf'
  fake.write_bytes(b'%PDF')
  with pytest.raises(ValueError, match='Unexpected Zaman report'):
    extract(spec, fake)
  ####
####


def test_secondary_high_speed_check_repeats_known_profiles_without_changing_the_pressure_study():
  model = json.loads(PROTOCOL.read_bytes())['model']
  report = json.loads(jets.RESULT.read_bytes())
  trial = jets._rounded(jets.high_speed_checks(model))
  assert trial == report['high_speed']
  aligned = [t for t in trial['trials'] if t['aligned']]
  assert [t['shear'] for t in aligned] == [.06, .07, .075, .105]
  for r in aligned:
    assert r['rings'] == 128 and r['stations'] == 1281
    assert r['eggers']['centerline_U_over_Ue']['points'] == 30
    assert r['thx5']['u_mps']['points'] == 2196 and r['thx5']['temperature_K']['points'] == 97
  ####
  for other in aligned[1:3]:
    assert other['thx5']['u_mps']['rms'] > aligned[0]['thx5']['u_mps']['rms']
    assert other['thx5']['temperature_K']['rms'] < aligned[0]['thx5']['temperature_K']['rms']
  ####
####


def test_published_differences_and_rate_rankings_are_independent_by_quantity():
  result = json.loads(jets.RESULT.read_bytes())
  residuals = defaultdict(list)
  for run in result['studies']:
    for trial in run['trials']:
      for obs in trial['comparisons']:
        identifier = (run['nozzle'], trial['shear'], obs['observable'])
        x = (trial['grids'][-1]['probes'][obs['id']]['measured_cut'] if obs['observable'] == 'flow_ratio'
             else trial['rates'][obs['observable']])
        assert x == obs['prediction']
        residuals[identifier].append(x-obs['observed'])
      ####
    ####
  ####
  assert len(result['scores']) == len(residuals) == 20
  rms = defaultdict(dict)
  for score in result['scores']:
    n, a, k = (score[s] for s in ('nozzle', 'shear', 'observable'))
    errors = residuals.pop((n, a, k))
    assert len(errors) == score['n']
    assert np.mean(errors) == pytest.approx(score['bias'], abs=1.e-7)
    rms[n, k][a] = np.linalg.norm(errors)/sqrt(len(errors))
    assert rms[n, k][a] == pytest.approx(score['rms'], abs=1.e-7)
    if a == .06 and k != 'flow_ratio':
      assert max(errors) < 0 and score['below'] == score['n']
    ####
  ####
  for (_, key), errors in rms.items():
    assert min(errors, key=errors.__getitem__) == (.07 if key == 'K' else .075)
  ####
####


@pytest.mark.parametrize(('nozzle', 'mach', 'branch'), [
  ('convergent', .31, 'unchoked'), ('convergent', 1.63, 'sonic'),
  ('divergent', .71703, 'internal-shock'), ('divergent', 1.48816, 'supersonic'),
])
def test_pressure_thrust_and_inverse_speed_use_exit_values(nozzle, mach, branch):
  spec = json.loads(PROTOCOL.read_bytes())['model']
  case = jets.launch(spec, nozzle, mach, .07)
  e = discharge(case)
  assert e.branch == branch
  exit_area = pi*e.diameter_m**2/4
  xi = 1.+(e.pressure_Pa-case.ambient_pressure_Pa)*exit_area/(e.mass_flow_kgps*e.speed_mps)
  k = .28*sqrt(xi*case.ambient_pressure_Pa/e.pressure_Pa*e.temperature_K/case.ambient_temperature_K)
  rates = jets.limiting_rates(case)
  assert rates['thrust_ratio'] == pytest.approx(xi)
  assert rates['K'] == pytest.approx(k)
  assert rates['C'] == pytest.approx(.505*k/xi)
  if branch == 'supersonic':
    return
  ####
  # At Mach 1.63 a 5% band closes near 201 D. The interior node
  # there cannot be used as a centerline velocity sample.
  observed = [r for r in csv.DictReader(StringIO(OBSERVED.read_text(encoding='utf-8')))
              if r['nozzle'] == nozzle and float(r['Mach_j']) == mach]
  core = jets.solve_core(case, e)
  actual = jets.evaluate(case, core, [32, 161], observed)
  assert actual['direct'] == pytest.approx(dict(K=k, C=.505*k/xi), rel=1.e-6)
  report = json.loads(jets.RESULT.read_bytes())
  saved, = (s for s in report['studies'] if s['nozzle'] == nozzle and s['mach_j'] == mach)
  assert jets._rounded(actual) == saved['trials'][1]['grids'][0]
####
