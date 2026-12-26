"""Independent checks of the low-speed crosswind tracer experiment."""

from __future__ import annotations

from hashlib import sha256
import json

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.products.full_regions import sample_sr, solve_full_plume
from scripts import validate_wind_dilution as wind
from scripts.digitize_su_crosswind import PROTOCOL, extract


def test_crosswind_experiment_binds_every_observation_and_input_to_the_viewer(tmp_path):
  p = json.loads(PROTOCOL.read_text(encoding='utf-8'))
  result = wind._report(wind.study())
  assert result['protocol_sha256'] == sha256(PROTOCOL.read_bytes()).hexdigest()
  assert result == json.loads(wind.REPORT.read_bytes())
  assert wind.render(result) == wind.VIEW.read_text(encoding='utf-8')
  assert len(result['trials']) == 10
  assert len({trial['digest'] for trial in result['trials'].values()}) == 9
  assert len(result['observations']) == 2
  for trial in result['trials'].values():
    assert trial['status'] == 'modeled' and trial['error_bound'] <= 1.e-7
    case = FullPlumeCase.model_validate_json(json.dumps(trial['config']), strict=True)
    assert canonical_digest(case) == trial['digest']
    for position, scores in trial['positions'].items():
      data = result['observations'][position]
      counts = [100, 63, 12] if position == 'flush' else [97, 60, 12]
      assert np.allclose(np.add(data['wake_rd'], data['outer_rd']), data['width_rd'], rtol=.065)
      for i, (key, source) in enumerate((('penetration_D', 'penetration_rd'), ('peak_tracer', 'tracer_ratio'), ('width_D', 'width_rd'))):
        metric = scores['metrics'][key]
        assert metric['n'] == len(metric['values']) == len(data[source]) == counts[i]
        diff = np.array(metric['values'])-np.array(data[source])*(1. if i == 1 else trial['velocity_ratio'])
        assert metric['bias'] == pytest.approx(diff.mean(), abs=2.e-7)
        assert metric['rms'] == pytest.approx(np.linalg.norm(diff)/np.sqrt(counts[i]), abs=2.e-7)
        assert metric['max_abs'] == pytest.approx(abs(diff).max(), abs=2.e-7)
      ####
      assert [x['level'] for x in scores['crossings']] == [.5, .2, .1]
      for r in scores['crossings']:
        a, b, c = r['observed_D']
        assert a < b < c
        assert b < 25.
        assert r['error_percent'] == pytest.approx(100*(r['predicted_D'][1]/b-1.), abs=2.e-6)
      ####
    ####
  ####
  fake = tmp_path/'unrelated.pdf'
  fake.write_bytes(b'%PDF')
  with pytest.raises(ValueError, match='Stanford'):
    extract(fake, p)
  ####
####


def test_tracer_number_density_is_distinct_from_exhaust_fraction_and_width_is_local():
  p = json.loads(PROTOCOL.read_bytes())
  c = wind.source(p, 'guide')
  flow = solve_full_plume(c)
  e, profile = flow.core.source, flow.profile
  assert profile is not None and flow.core.route == 'subsonic'
  assert e.speed_mps == pytest.approx(16.9) and e.diameter_m == pytest.approx(.00453)
  assert c.wind_speed == 2.95 and c.gas.molar_mass_kg_per_mol > c.ambient_gas.molar_mass_kg_per_mol
  assert c.gas.species_mass_fractions[1].mass_fraction == pytest.approx(.1*.0580791/c.gas.molar_mass_kg_per_mol)
  curves = wind._curves(p, flow)
  for k in (0, 80, 200, 500, len(curves['path'])-1):
    arc = flow.sections.arc_m[k]
    center = sample_sr(flow, float(arc), 0.)
    assert center and center.exhaust_mass_fraction == curves['exhaust'][k]
    peak = center.exhaust_mass_fraction*center.density_kgpm3/e.density_kgpm3
    assert peak == pytest.approx(curves['tracer'][k])
    radius = curves['width'][k]*e.diameter_m/2
    inside = sample_sr(flow, float(arc), float(radius*(1.-1.e-10)))
    outside = sample_sr(flow, float(arc), float(radius*(1.+1.e-10)))
    assert inside and inside.exhaust_mass_fraction*inside.density_kgpm3/e.density_kgpm3 >= .2*peak
    assert not outside or outside.exhaust_mass_fraction*outside.density_kgpm3/e.density_kgpm3 < .2*peak
  ####
  assert curves['tracer'][500] < curves['exhaust'][500]
  report = json.loads(wind.REPORT.read_bytes())['trials']
  controls = report['guide']
  for name, value in (('flush', 20.78), ('projecting', 19.87)):
    observed = controls['positions'][name]['crossings'][-1]
    assert observed['observed_D'][1] == pytest.approx(value, abs=.005)
    assert observed['predicted_D'][1] == pytest.approx(24.97, abs=.005)
    assert observed['predicted_D'][0] > observed['observed_D'][2]
    assert observed['predicted_D'][2] < controls['exhaust_regions'][-1]['end_D']
  ####
  study = controls['positions']['projecting']['metrics']
  faster = report['uptake-1.5']['positions']['projecting']['metrics']
  assert faster['peak_tracer']['rms'] < study['peak_tracer']['rms']
  assert faster['width_D']['rms'] > study['width_D']['rms']
  assert faster['penetration_D']['rms'] > study['penetration_D']['rms']
####


def test_crossings_require_brackets_and_scores_do_not_extrapolate():
  path = np.array([1., 2., 4., 8.])
  concentration = np.array([1., .4, .7, .2])
  assert wind._crossing(path, concentration, .1) is None
  assert wind._crossing(path, concentration, 1.1) is None
  assert wind._crossing(path, concentration, .5)[0] == 4.
  with pytest.raises(ValueError, match='outside'):
    wind._score([9.], [.1], path, concentration)
  ####
####
