"""The NASA TP-1207 checks never grant a separated plume or extend the fitted data."""

from __future__ import annotations

from collections import Counter
import csv
from hashlib import sha256
import json
from math import nextafter, pi
from pathlib import Path

import pytest

from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge, study_nozzle
from scripts import nozzle_attachment as wall
from scripts import validate_nozzle_attachment as study


def case(family='bell', ratio=25., ambient=54019.9, wind=(0., 0., 0.), gamma=1.4):
  src = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'
  base = FullPlumeCase.model_validate_json(src.read_bytes(), strict=True)
  shape, contour = study_nozzle(family, base.geometry.throat, 'test', ratio, 15.)
  values = base.model_dump()
  values['gas']['gamma'] = gamma
  values.update(geometry=shape, contour=contour, family=family, ambient_pressure_Pa=ambient, wind_mps=wind)
  return FullPlumeCase.model_validate(values)
####


def test_appendix_exit_limit_and_two_designs():
  study.specification()
  example = study.reference()
  assert example['mach'] == pytest.approx(3.69410637)
  assert example['exit_limit'] == pytest.approx(40.0619448)
  assert abs(example['exit_limit']-example['read_from_figure_A3']) < 2.
  for x in (4., 8., 100., 300.):
    v = 1.+.39*x
    assert wall.exit_check(v, x, x) == ('possible', 1., 1.)
    assert wall.exit_check(nextafter(v, 1.e3), x, x)[0] == 'above'
  ####
  assert wall.exit_check(40., 99., 102.)[0] == 'disagree'
  for x in (3.99, 300.01):
    assert wall.exit_check(5., x, 10.) == ('outside-design-range', None, None)
    with pytest.raises(ValueError, match='outside'):
      wall.exit_limit(x)
    ####
  ####
  with pytest.raises(ValueError, match='finite'):
    wall.exit_check(float('nan'), 4., 5.)
  ####
####


def test_bell_crossing_is_an_upstream_ideal_state_on_the_actual_wall():
  launch = case()
  original = launch.model_dump_json()
  source = discharge(launch)
  result = wall.assess(launch)
  assert result.exit_check == 'outside-design-range' and result.margin is None
  point = result.point
  assert point is not None and result.wall_check == 'candidate'
  assert point.length_fraction == pytest.approx(.42159, abs=1.e-4)
  assert point.mach == pytest.approx(3.9981, abs=1.e-4)
  assert point.pressure_Pa == pytest.approx(13381., abs=1.)
  assert point.temperature_K == pytest.approx(190.62, abs=.01)
  loc = launch.contour.sample(launch.contour.throat_station_m+point.from_throat_m)
  assert loc.wall_radius_m == pytest.approx(.5*point.diameter_m)
  assert point.density_kgpm3*point.speed_mps*pi*loc.wall_radius_m**2 == pytest.approx(source.mass_flow_kgps)
  assert point.area_ratio < 1.+.8*(launch.geometry.area_ratio-1.)
  assert '42.2%' in wall.notice(launch)
  assert discharge(launch) == source and launch.model_dump_json() == original
####


def test_separate_domain_guards_at_the_exit_and_inside_the_nozzle():
  assert wall.assess(case(ambient=26436.)).wall_check == 'outside-fit'
  assert wall.assess(case('round')).wall_check == 'no-wall'
  assert wall.assess(case('cone')).wall_check == 'not-contoured'
  assert wall.assess(case('wide', 64.)).point is not None
  assert wall.assess(case(ambient=0.)).exit_check == 'vacuum'
  assert wall.assess(case(ambient=2000.)).exit_check == 'not-overexpanded'
  assert wall.assess(case(wind=(1., 0., 0.))).exit_check == 'external-flow'
  assert wall.assess(case(wind=(0., 50., 0.))).point is None
  assert wall.assess(case(gamma=1.2)).exit_check == 'other-gamma'
  assert wall.assess(case('round', 1.)).exit_check == 'no-divergence'
  assert wall.assess(case(ambient=2026499.)).exit_check == 'unchoked'
  # A root in the fit may be too close to the exit even for a specific contour.
  assert wall.assess(case(ratio=11.)).wall_check == 'exit-deviation'
  assert wall.assess(case(ratio=9.)).wall_check == 'past-exit'
  for mach in (2.39, 4.51):
    with pytest.raises(ValueError, match='outside'):
      wall.bell_ratio(mach)
    ####
  ####
  assert wall.bell_ratio(2.4) == pytest.approx(.433136)
  assert wall.bell_ratio(4.5) == pytest.approx(.23015)
####


def test_nozzle_study_retains_exclusions_and_has_no_new_pressure_counts():
  report = json.loads(study.REPORT.read_bytes())
  assert not report['production_claim_allowed']
  assert report['source'] == study.specification()['source']
  assert report['protocol_sha256'] == sha256(study.PLAN.read_bytes()).hexdigest()
  assert report['estimates_sha256'] == sha256(study.SIZES.read_bytes()).hexdigest()
  for p in (study.TABLE, study.POINTS):
    assert report['sha256'][p.name] == sha256(p.read_bytes()).hexdigest()
  ####
  with study.TABLE.open(encoding='utf-8') as f:
    rows = list(csv.DictReader(f))
  ####
  assert len(rows) == len({r['case_id'] for r in rows}) == report['cases'] == 9732
  assert Counter(r['exit_check'] for r in rows) == report['exit']
  assert Counter(r['wall_check'] for r in rows) == report['wall']
  assert all(r['production_allowed'] == 'no' for r in rows)
  assert all(not r['complete_cells'] for r in rows if r['route'] == 'bulk')
  with study.POINTS.open(encoding='utf-8') as f:
    points = list(csv.DictReader(f))
  ####
  assert points == [r for r in rows if r['wall_check'] == 'candidate'] and points
  table = {r['case_id']: r for r in rows}
  for r in points:
    assert r['nozzle'] in ('bell', 'wide')
    assert float(r['crosswind_mps']) == 0. and float(r['gamma']) == 1.4
    m = float(r['wall_mach'])
    assert 2.4 <= m <= 4.5
    assert 0. < float(r['wall_length_fraction']) < 1.
    assert float(r['wall_pressure_Pa'])/float(r['ambient_Pa']) == pytest.approx(wall.bell_ratio(m), rel=1.e-6)
    assert float(r['wall_diameter_m']) < float(r['exit_diameter_m'])
  ####
  assert table['alt-bell25-10km-still']['wall_check'] == 'outside-fit'
  assert table['alt-bell25-05km-wind']['exit_check'] == 'external-flow'
  with study.SIZES.open(encoding='utf-8') as f:
    for saved in csv.DictReader(f):
      if saved['at_least'] and float(saved['at_least']):
        continue
      ####
      row = table.pop(saved['case_id'])
      assert all(saved[k] == row[k] for k in study.SOURCE)
    ####
  ####
  assert not table
  page = study.VIEW.read_text(encoding='utf-8')
  doc = json.loads(page.split('id="study" type="application/json">', 1)[1].split('</script>', 1)[0])
  assert doc['report'] == report and list(rows[0]) == doc['columns']
  assert study.render(report, doc['columns'], doc['rows']) == page
  for record, (values, gas, trace) in zip(rows, doc['rows'], strict=True):
    assert [('' if v is None else str(v)) for v in values] == list(record.values())
    assert len(gas) == (len(study.LEVELS) if record['status'] == 'modeled' else 0)
    assert len(trace) == (97 if record['wall_check'] == 'candidate' else 0)
  ####
####
