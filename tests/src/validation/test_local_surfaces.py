"""The offline guide must export only the selected connected volumes."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products.full_regions import FullPlumeCase, solve_full_plume
from scripts import coverage_surfaces as guide

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope='module')
def wind():
  raw = json.loads((ROOT/'fixtures/products/visual_full_v1.json').read_bytes())
  raw['march']['rings'] = 16
  raw['verification_rings'] = []
  case = FullPlumeCase.model_validate_json(json.dumps(raw))
  flow = solve_full_plume(case)
  inventory = guide.local.spatial_inventory(flow, ())
  files = {}
  readings = {}
  for tag in ('mach', 'pressure', 'hot'):
    limit = guide.local.LIMITS[tag]
    sample = guide.local._measure(flow, tag, limit, inventory)
    columns = list(sample['metrics'])
    parts = [[row[k] for k in columns] for row in sample['pockets']]
    readings[tag] = [list(sample['metrics'].values()), sample['spans'], None, parts]
    report = guide.select_gas(flow, [limit], inventory=inventory)
    files[tag] = guide.surface(flow, tag, report)
  ####
  key = 'round-9-0/under'
  point = dict(input=case.model_dump(mode='json'), input_digest_sha256=canonical_digest(case),
               wind='cross', route=flow.core.route, complete_cells=flow.completed_cells,
               case_id=case.case_id, readings=readings)
  data = dict(settings={key: dict(standard=[point])}, columns=columns)
  return data, (key, 'standard', [point]), [files]
####


def test_surface_guide_carries_labels_and_refuses_changed_inputs(wind):
  data, job, results = wind
  point = job[2][0]
  assert results[0]['hot'] is None
  pressure = results[0]['pressure']
  record = guide.read_selection(pressure, point, 'pressure')
  assert len(record['parts']) > 1
  assert record['scene']['route'] == 'train'
  assert record['scene']['wind_mps'] == [0., 50., 0.]
  assert record['scene']['production_claim_allowed'] is False
  assert record['scene']['color_channels'] == guide.COLUMNS
  total = sum(p['volume_m3'] for p in record['parts'])
  assert total == pytest.approx(record['scene']['selection']['volume_m3'], rel=1.e-9)
  assert guide.restrict(data, [job[0]]) == data
  with pytest.raises(ValueError, match='Unknown nozzle'):
    guide.restrict(data, ['missing'])
  ####
  with pytest.raises(ValueError, match='Wrong pocket data'):
    guide.read_selection(pressure, point, 'mach')
  ####
  changed = deepcopy(data)
  changed['settings'][job[0]]['standard'][0]['input']['wind_mps'][1] += 1.
  with pytest.raises(ValueError, match='changed input'):
    list(guide.assemble(changed, [job], [results]))
  ####
  altered = deepcopy(data)
  cuts = altered['settings'][job[0]]['standard'][0]['readings']
  cuts['pressure'][3][0][data['columns'].index('volume_m3')] *= 2.
  with pytest.raises(ValueError, match='Changed pocket'):
    list(guide.assemble(altered, [job], [results]))
  ####
  row = cuts['pressure'][3][0]
  row[data['columns'].index('volume_m3')] /= 2.
  edge = data['columns'].index('reaches_edge')
  row[edge] = not row[edge]
  with pytest.raises(ValueError, match='Changed pocket'):
    list(guide.assemble(altered, [job], [results]))
  ####
  with pytest.raises(ValueError, match='Missing one or more'):
    list(guide.assemble(data, [], []))
  ####
####


@pytest.mark.parametrize('single', [True, False])
def test_surface_exports_close_every_edge_and_retain_volume(tmp_path, wind, single):
  data, job, results = wind
  output = tmp_path/('gas.html' if single else 'gas.zip')

  def files():
    return guide.assemble(data, [job], [results], embedded=single)
  ####

  def interrupted():
    yield 'surfaces/test.js', 'incomplete'
    raise ValueError('calculation failed')
  ####

  with pytest.raises(ValueError, match='calculation failed'):
    guide.write(interrupted(), output)
  ####
  assert not output.exists()
  guide.write(files(), output)
  guide.write(files(), output, check=True)
  with pytest.raises(FileExistsError):
    guide.write(files(), output)
  ####
  if single:
    page = output
  else:
    with ZipFile(output) as archive:
      assert archive.namelist() == ['surfaces/'+job[2][0]['input_digest_sha256']+'.js', 'index.html']
      archive.extractall(tmp_path)
    ####
    page = tmp_path/'index.html'
  ####
  assert 'Inspect in 3D' in page.read_text(encoding='utf-8')
  node = shutil.which('node')
  if not node:
    pytest.skip('Node required to verify browser GLB generation')
  ####
  command = [node, str(ROOT/'scripts/check_gas_surfaces.cjs'), str(page)]
  if single:
    command += ['--colors', '--individual']
  ####
  result = json.loads(subprocess.run(command, capture_output=True, check=True).stdout)
  assert (result['settings'], result['fields'], result['empty'], result['volumes']) == (1, 1, 1, 2)
  assert result['meshes'] > 2 and result['triangles'] > 0
  assert 0. < result['peak'] < .005
####
