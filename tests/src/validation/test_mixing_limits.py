"""Whole-plume extent when all three local tolerances are chosen independently."""

from __future__ import annotations

import csv
from io import StringIO
from itertools import product
import json
import shutil
import subprocess

import pytest

from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts import coverage_extent as study
from scripts.coverage_matrix import COVERAGE, MASTER, csv_text
from scripts.coverage_sizes import render_sizes


def _guide_cases():
  ids = ('T2-A2-G2-under-still', 'T2-A2-G2-under-wind', 'npr-round25-1.25-still')
  keys = tuple('{"case_id":"'+s+'"' for s in ids)
  with (COVERAGE/'sizes.html').open(encoding='utf-8') as stream:
    saved = {r['case_id']: r for line in stream if line.startswith(keys)
             for r in [json.loads(line.rstrip().removesuffix(','))]}
  ####
  return [saved[name] for name in ids]
####


@pytest.fixture(scope='module')
def sample():
  rows = _guide_cases()
  before = json.dumps(rows)
  groups = list(study.jobs(rows))
  text = study.assemble(groups, map(study.evaluate, groups))
  assert before == json.dumps(rows)
  return rows, text, study.bind(rows, text)
####


def test_endpoint_includes_every_local_constraint_and_matches_a_separate_solve(sample):
  rows, _, table = sample
  for r in rows:
    events = table['cases'][r['case_id']]
    assert len(events) == 9
    for choices in product(range(3), repeat=3):
      sites = [events[g*3+i] for i, g in enumerate(choices)]
      endpoint = max(sites, key=lambda x: x[0])
      for i, g in enumerate(choices):
        assert endpoint[12+i] <= study.GOALS[g][i]*(1.+1.e-7)
      ####
    ####
    if r['route'] == 'subsonic':
      # The weak jet starts inside the 20 m/s limit. No volume or
      # moments of gas exist upstream of the nozzle plane.
      assert events[5][0] == 0 and events[5][4:7] == [0., 0., 0.]
      assert events[5][7:11] == [None]*4 and events[5][-1] < 20.
      assert events[8][0] > 0.
    ####
    case = FullPlumeCase.model_validate_json(json.dumps(r['input']), strict=True)
    core = study._launch(case, r)
    for choices in ((0, 2, 1), (1, 0, 2), (2, 2, 2)):
      limits = [study.GOALS[g][i] for i, g in enumerate(choices)]
      end = max((events[g*3+i] for i, g in enumerate(choices)), key=lambda x: x[0])
      direct = _couple(case.with_mixing_limits(*limits), core)
      s = direct.sections
      ref = spatial_inventory(direct).regions[0]
      assert end[:4] == pytest.approx([direct.end_m, 2*s.radius_m.max(), *s.center_m[-1, :2]], rel=1.e-6)
      for i, name in enumerate(('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg')):
        assert end[4+i] == pytest.approx(ref[name], rel=1.e-5)
      ####
      for i, name in enumerate(('temperature_K', 'pressure_Pa', 'density_kgpm3')):
        assert end[7+i] == pytest.approx(ref['fields'][name][1], rel=1.e-5)
      ####
      assert end[10] == pytest.approx(ref['fields']['mach'][2], rel=1.e-5)
      assert end[11] == pytest.approx(2*s.radius_m[-1], rel=1.e-6)
    ####
  ####
####


def test_mixing_limits_reject_stale_controls_partial_and_inconsistent_recovery(sample):
  rows, text, _ = sample
  records = list(csv.DictReader(StringIO(text)))
  with pytest.raises(ValueError, match='Invalid mixing control'):
    study.evaluate([dict(rows[0], input_digest_sha256='stale')])
  ####
  with pytest.raises(ValueError, match='Missing recovery'):
    study.bind(rows, csv_text(records[:-1]))
  ####
  for changes in (
    {'case_id': 'other'}, {'criterion': 'temperature'}, {'input_digest_sha256': 'wrong'},
    {'maximum_flux_error_bound': 'nan'}, {'limit': '3'}, {'status': 'withheld'}, {'tip_max_exhaust': '0.8'},
    {'gas_mass_kg': '100000000'}, {'end_x_m': '1.e20'}, {'volume_mean_temperature_K': 'nan'},
  ):
    with pytest.raises(ValueError):
      study.bind(rows, csv_text([dict(records[0], **changes), *records[1:]]))
    ####
  ####
  with pytest.raises(ValueError, match='Incomplete mixing'):
    study.bind(rows, csv_text(records[9:]))
  ####
####


def test_all_27_downloads_preserve_the_source_and_set_only_the_requested_limits(sample):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to execute the size guide')
  ####
  rows, _, table = sample
  template = render_sizes(rows, limits=table)
  program = template[template.index('const limitNames='):template.index('const limitFormat=')]
  program += template[template.index('function recoveryChoice('):template.index('function showLimits(')]+"""
const [c,study]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const lines=limitRows(c,study.cases[c.case_id],study);
console.log(JSON.stringify([lines,lines.slice(1).map(line=>limitsInput(c,line.slice(3,6))),c]));
"""
  result = subprocess.run([node, '-e', program], input=json.dumps([rows[1], table]), text=True, capture_output=True, check=True)
  lines, inputs, after = json.loads(result.stdout)
  assert len(lines) == 28 and len(inputs) == 27 and after == rows[1]
  assert len({case['case_id'] for case in inputs}) == 27
  control = FullPlumeCase.model_validate_json(json.dumps(rows[1]['input']), strict=True)
  for key, record, source in zip(product(range(3), repeat=3), lines[1:], inputs, strict=True):
    data = dict(zip(lines[0], record, strict=True))
    values = tuple(study.GOALS[n][i] for i, n in enumerate(key))
    assert data['end_m'] == max(data[k+'_recovery_m'] for k in ('exhaust', 'temperature', 'velocity'))
    case = FullPlumeCase.model_validate_json(json.dumps(source), strict=True)
    assert case.model_dump(exclude={'case_id'}) == control.with_mixing_limits(*values).model_dump(exclude={'case_id'})
  ####
####


def test_published_mixing_limits_reproduce_the_guide_and_roadmap():
  document = (COVERAGE/'sizes.html').read_text(encoding='utf-8')
  data = json.loads(document.split('id="sizes-data">', 1)[1].split('</script>', 1)[0])
  rows = data['cases']
  study_data = study.bind(rows, study.OUTPUT.read_text(encoding='utf-8'))
  assert data['limitsStudy'] == json.loads(json.dumps(study_data))
  assert data['limitsStudy']['cases'].keys() == {c['case_id'] for c in rows if c['status'] == 'modeled'}
  assert 'id="endRules"' in document
  assert '\n'.join(study.summary(rows, study_data)).strip() in MASTER.read_text(encoding='utf-8')
####
