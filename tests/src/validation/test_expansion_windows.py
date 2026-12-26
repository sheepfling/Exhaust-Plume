"""Free expansion volume, observation limits and independent integral checks."""

from collections import Counter
import csv
import json
from math import pi

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.nozzle import ThroatConfiguration
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products.full_regions import solve_full_plume
from exhaust_plume.products.visual_cli import main
from scripts.coverage_expansion import COVERAGE, RATIOS, continuous_exit, windows
from scripts.coverage_full import FIXTURE, _contour


def _rows(name):
  with (COVERAGE/name).open(encoding='utf-8', newline='') as handle:
    return {r['case_id']: r for r in csv.DictReader(handle)}
  ####
####


def _vacuum():
  return FullPlumeCase.model_validate_json(FIXTURE.read_bytes()).with_conditions(
    ambient_pressure_Pa=0., crosswind_mps=(0., 0.),
  )
####


def test_expansion_viewer_never_turns_a_retained_section_into_a_plume_endpoint():
  html = (COVERAGE/'expansion.html').read_text(encoding='utf-8')
  payload = json.loads(html.split('<script id="full-data" type="application/json">')[1].split('</script>')[0])
  rows = _rows('expansion_v1.csv')
  main_study = {k: r for k, r in _rows('full_plumes_v1.csv').items() if r['route'] == 'free'}
  names = {r['source_id'] for r in rows.values()}
  assert len(names) == 161 and len(main_study) == 267
  assert names == {r['source_id'] for r in main_study.values()}
  assert len(rows) == len(payload['cases']) == len(names)*len(RATIOS)
  assert Counter(float(r['requested_density_ratio']) for r in rows.values() if r['distance_to_density_m']) == {
    .9: 161, .5: 161, .1: 161, .01: 159, .001: 149, .0001: 99,
  }
  assert sum(bool(r['integral_length_m']) for r in rows.values()) == 612
  for record in payload['cases']:
    case = FullPlumeCase.model_validate_json(json.dumps(record['config']), strict=True)
    r = rows.pop(case.case_id)
    assert record['source_digest_sha256'] == r['source_digest_sha256'] == canonical_digest(case)
    assert not record['production_claim_allowed'] and r['production_allowed'] == 'no'
    assert record['plume_end_m'] is record['shock_end_m'] is record['wave_count'] is None
    assert not r['plume_end_m'] and not r['shock_end_m'] and not record['wind_coupled']
    assert record['route'] == r['route'] == 'free' and record['ranges']['exhaust_fraction'] == [1., 1.]
    assert record['retained']['crosswind_drift_m'] == 0.
    assert payload['plots'][record['plot']]['depth'] == 1
    assert float(r['retained_length_m']) == record['retained']['path_length_m']
    assert float(r['max_diameter_m']) == record['retained']['maximum_diameter_m']
    assert float(r['maximum_core_knudsen']) < case.knudsen_limit
    assert float(r['relative_error_bound']) <= 1.e-7
    requested = float(r['requested_density_ratio'])
    actual = float(r['actual_density_ratio'])
    assert requested == case.extent.free_density_ratio
    assert actual == record['expansion']['actual_density_ratio']
    assert float(r['terminal_density_kgpm3']) == pytest.approx(float(r['exit_density_kgpm3'])*actual)
    assert float(r['terminal_pressure_Pa']) == pytest.approx(float(r['exit_pressure_Pa'])*actual**case.gas.gamma)
    assert float(r['terminal_temperature_K']) == pytest.approx(float(r['exit_temperature_K'])*actual**(case.gas.gamma-1))
    assert float(r['terminal_mach']) == record['ranges']['mach'][1]
    if r['reached_density'] == 'True':
      assert r['extent_status'] == 'density-window' and requested == actual
      assert r['distance_to_density_m'] == r['retained_length_m']
    else:
      assert r['extent_status'] == 'ambient-pressure' and actual > requested
      assert not r['distance_to_density_m']
      assert float(r['terminal_pressure_Pa']) == pytest.approx(case.ambient_pressure_Pa)
    ####
    assert float(r['relative_length_change']) < 1.e-4
    assert float(r['relative_diameter_change']) < 1.e-5
    if case.lip_slope:
      assert not r['integral_length_m'] and not r['integral_diameter_m']
    else:
      assert float(r['length_256_m']) == pytest.approx(float(r['integral_length_m']), rel=6.e-6)
      assert float(r['diameter_256_m']) == pytest.approx(float(r['integral_diameter_m']), rel=5.e-7)
    ####
    assert (case.case_id in main_study) == (r['in_main_study'] == 'True') == (requested == .0001)
    if requested == .0001:
      for k in ('retained_length_m', 'max_diameter_m', 'extent_status', 'volume_m3', 'source_digest_sha256'):
        assert r[k] == main_study[case.case_id][k]
      ####
    ####
  ####
  assert not rows
####


def test_expansion_at_custom_density_and_local_guard_are_independent_of_plot_length():
  case = _vacuum()
  assert case.with_density_window(.0001) is case
  expected = (.99306191, 1.05533991)
  reference = continuous_exit(case, discharge(case), .1)
  assert reference == pytest.approx(expected, rel=1.e-7)
  initial = solve_full_plume(case.with_density_window(.1))
  assert initial.stop == 'density-window'
  assert (initial.sections.arc_m[-1], 2*initial.sections.radius_m[-1]) == pytest.approx(reference, rel=1.e-4)
  # Put the jet continuum limit inside the usual density window.
  small = case.with_exit_diameter(.001)
  last = []
  for ratio in (.0001, .00001, 1.e-30, 1.e-300):
    run = solve_full_plume(small.with_density_window(ratio))
    core = run.core.sections
    assert run.stop == 'jet-knudsen-limit' and run.end_m is None and run.shock_end_m is None
    assert core is not None and len(core.x_m) == 97
    local = small.knudsen(core.static_pressure_Pa[:, 0], core.static_temperature_K[:, 0], 2*core.outer_radius_m[:, -1])
    assert np.max(local) <= small.knudsen_limit
    assert local[-1] == pytest.approx(small.knudsen_limit, rel=1.e-8)
    last.append((core.x_m[-1], core.outer_radius_m[-1, -1]))
  ####
  np.testing.assert_allclose(last, [last[0]]*len(last), rtol=1.e-8)
  for ratio in (0., -1., 1., np.inf, np.nan):
    with pytest.raises(ValueError):
      case.with_density_window(ratio)
    ####
  ####
  with pytest.raises(ValueError, match='rarefied'):
    case.with_conditions(ambient_pressure_Pa=101325.).with_density_window(.1)
  ####
####


def test_cold_window_retains_the_local_limit_in_every_ring():
  # Stress the energy subtraction with a helium-like gamma and a very
  # large exit. No material property accuracy is claimed at these T.
  initial = next(c for name, _, c in windows() if name == 'T1-A1-G3-vacuum')
  case = initial.with_exit_diameter(10.).with_density_window(1.e-200)
  flow = solve_full_plume(case)
  s = flow.core.sections
  assert s is not None and flow.stop == 'jet-knudsen-limit'
  kn = case.knudsen(s.static_pressure_Pa, s.static_temperature_K, 2*s.outer_radius_m[:, -1, None])
  assert np.max(kn) <= case.knudsen_limit
  np.testing.assert_allclose(kn[-1], case.knudsen_limit, rtol=1.e-8)
####


def test_cli_vacuum_ratio_changes_geometry_and_remains_unmixed(tmp_path):
  args = ['--config', str(FIXTURE), '--output-dir', str(tmp_path), '--free-density-ratio', '.5']
  with pytest.raises(SystemExit):
    main(['--washed', *args])
  ####
  with pytest.raises(SystemExit):
    main(['--full', *args])
  ####
  assert main(['--full', *args, '--ambient-pressure', '0', '--crosswind', '0', '0', '--channel', 'density']) == 0
  data = json.loads((tmp_path/'visual_full.json').read_bytes())
  assert data['stop'] == 'density-window' and data['plume_end_m'] is None
  assert data['config']['extent']['free_density_ratio'] == .5
  assert data['retained']['path_length_m'] == pytest.approx(.36398814)
  assert data['mesh_channel'] == 'density_kgpm3' and data['ranges']['exhaust_fraction'] == [1., 1.]
  assert (tmp_path/'visual_full_cutaway.glb').stat().st_size > 0
####


def test_cr_191112_case_6_requires_kinetic_exit_before_claiming_a_window():
  # Meissner, NASA CR-191112, tables 2-1, 4-1 and 4-2. Ideal exit screen
  # only. No probe pressure is interpreted as a static gas property.
  geometry, wall = _contour('cone', ThroatConfiguration(area_m2=pi*(.00318/2)**2), 'cr191112', 100., 20.)
  case = FullPlumeCase.model_validate({
    **_vacuum().model_dump(), 'case_id': 'cr191112-case-6', 'geometry': geometry, 'contour': wall, 'family': 'cone',
    'total_pressure_Pa': 6420., 'total_temperature_K': 700., 'ambient_pressure_Pa': .032,
    'gas': {'gamma': 1.4, 'molar_mass_kg_per_mol': .0280134,
            'species_mass_fractions': ({'species': 'N2', 'mass_fraction': 1.},)},
  })
  source = discharge(case)
  assert case.knudsen(source.pressure_Pa, source.temperature_K, source.diameter_m) == pytest.approx(.02771402)
  with pytest.raises(ValueError, match='Exit itself requires a kinetic'):
    solve_full_plume(case)
  ####
####
