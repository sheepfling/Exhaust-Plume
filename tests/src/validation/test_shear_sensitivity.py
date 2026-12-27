"""Check that changing the rate of entrainment preserves the source and its pressure evidence."""

from __future__ import annotations

import csv
from io import StringIO
import json
import shutil
import subprocess

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts import coverage_shear as study
from scripts.coverage_matrix import COVERAGE, MASTER, csv_text
from scripts.coverage_sizes import render_sizes


@pytest.fixture(scope='module')
def sample():
  names = ('T2-A2-G2-under-still', 'T2-A2-G2-under-wind', 'npr-round64-1.02-still')
  keys = tuple('{"case_id":"'+s+'"' for s in names)
  with (COVERAGE/'sizes.html').open(encoding='utf-8') as stream:
    sources = {r['case_id']: r for line in stream if line.startswith(keys)
               for r in [json.loads(line.rstrip().removesuffix(','))]}
  ####
  rows = [sources[key] for key in names]
  original = json.dumps(rows)
  groups = list(study.jobs(rows))
  batches = [study.evaluate(g) for g in groups]
  text = study.assemble(groups, batches)
  assert json.dumps(rows) == original
  return rows, text, study.bind(rows, text), batches
####


def test_same_nozzle_and_cells_but_new_mixing_and_inventory(sample):
  rows, _, table, _ = sample
  assert rows[-1]['route'] == 'subsonic' and rows[-1]['complete_cells'] == 0
  for row in rows:
    case = study._control(row)
    core = study._launch(case, row)
    reference = row['regions'][0][0]
    for shear, values in zip(study.TRIALS, table['cases'][row['case_id']], strict=True):
      shock, large, cold, parts = values
      alternative = study.variant(case, shear)
      assert discharge(alternative) == core.source
      assert alternative.march == case.march and alternative.verification_rings == case.verification_rings
      assert case.mixing.shear_coefficient == .06 and alternative.mixing.shear_coefficient == shear
      assert alternative.mixing.crossflow_coefficient == case.mixing.crossflow_coefficient
      flow = _couple(alternative, core)
      assert flow.completed_cells == row['complete_cells']
      assert shock == pytest.approx(flow.shock_end_m, rel=1.e-7)
      assert flow.audit.maximum_error < 1.e-7
      assert parts[0][0] < reference
      assert large is False and cold is False
      full = spatial_inventory(flow).regions[0]
      assert parts[0][0] == pytest.approx(flow.end_m)
      assert parts[0][1] == pytest.approx(2.*flow.sections.radius_m.max())
      assert parts[0][2] == pytest.approx(full['volume_m3'])
      assert parts[0][4] == pytest.approx(full['exhaust_mass_kg'])
      for field in ('pressure_Pa', 'temperature_K', 'density_kgpm3', 'mach', 'speed_mps'):
        assert parts[0][study.FIELDS.index('volume_mean_'+field)] == pytest.approx(full['fields'][field][1])
      ####
    ####
  ####
####


def test_stale_shear_studies_are_rejected_and_invalid_turns_have_no_values(sample):
  rows, text, _, batches = sample
  records = list(csv.DictReader(StringIO(text)))
  with pytest.raises(ValueError, match='Invalid shear control'):
    study.evaluate([dict(rows[0], input_digest_sha256='changed')])
  ####
  for changes in (
    {'case_id': 'other'}, {'shear': '0.06'}, {'route': 'bulk'}, {'complete_cells': '0'},
    {'input_digest_sha256': 'changed'}, {'trial_digest_sha256': 'changed'}, {'maximum_error_bound': 'nan'},
    {'maximum_error_bound': '1.e-6'}, {'shock_end_m': ''}, {'low_temperature_caution': 'True'},
    {'volume_mean_mach': 'inf'}, {'exhaust_mass_kg': '0'}, {'at_least': '0.5'}, {'volume_m3': '0.01'},
  ):
    with pytest.raises(ValueError):
      study.bind(rows, csv_text([dict(records[0], **changes), *records[1:]]))
    ####
  ####
  with pytest.raises(ValueError, match='Extra records'):
    study.bind(rows, csv_text([*records, records[0]]))
  ####
  with pytest.raises(ValueError, match='truncated'):
    study.bind(rows, csv_text(records[:-1]))
  ####
  altered = json.loads(json.dumps(batches))
  trial = altered[0][1]['trials'][0]
  altered[0][1]['trials'][0] = dict(status='turn-withheld', shear=trial['shear'],
                                     trial_digest_sha256=trial['trial_digest_sha256'], regions=[])
  text = study.assemble(study.jobs(rows), altered)
  assert study.bind(rows, text)['cases'][rows[1]['case_id']][0] is None
  altered[0][0]['control']['regions'][1][0] *= 1.01
  with pytest.raises(ValueError, match='Shear control differs'):
    study.assemble(study.jobs(rows), altered)
  ####
####


def test_downloads_recreate_revised_inputs_without_changing_the_primary(sample):
  node = shutil.which('node')
  if not node:
    pytest.skip('Node.js is required to execute the size guide')
  ####
  rows, _, table, _ = sample
  html = render_sizes(rows, shear=table)
  program = html[html.index('function shearInput('):html.index('function showShear(')]+"""
const [c,rates]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
console.log(JSON.stringify([rates.map(v=>shearInput(c,v)),c]));
"""
  case = study._control(rows[1])
  result = subprocess.run([node, '-e', program], input=json.dumps([rows[1], table['trials']]),
                          text=True, capture_output=True, check=True)
  inputs, original = json.loads(result.stdout)
  assert original == rows[1]
  for a, data in zip(study.TRIALS, inputs, strict=True):
    actual = FullPlumeCase.model_validate_json(json.dumps(data), strict=True)
    assert canonical_digest(actual) == canonical_digest(study.variant(case, a))
  ####
####


def test_published_air_intake_comparisons_agree_with_csv_and_roadmap():
  html = (COVERAGE/'sizes.html').read_text(encoding='utf-8')
  data = json.loads(html.split('id="sizes-data">', 1)[1].split('</script>', 1)[0])
  rows = data['cases']
  study_data = study.bind(rows, study.OUTPUT.read_text(encoding='utf-8'))
  assert data['shearStudy'] == json.loads(json.dumps(study_data))
  assert len(study_data['cases']) == sum(c['status'] == 'modeled' for c in rows)
  assert 'id="shearCheck"' in html
  assert '\n'.join(study.summary(rows, study_data)).strip() in MASTER.read_text(encoding='utf-8')
####
