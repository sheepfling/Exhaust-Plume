"""A longer sonic entrance must preserve the earlier inlet state and all trial checks."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json

import pytest

from scripts import coverage_sonic_face as viewer, validate_sonic_contact as contact, validate_sonic_entrance as run
from scripts import validate_sonic_transfer as transfer


def _read(path):
  with path.open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


@pytest.fixture(scope='module')
def sample():
  return transfer.combined()
####


def test_only_the_registered_sonic_sources_are_extended():
  original = {group[0][2].case_id: group for group in run.face.groups(run.face.specifications())}
  groups = dict(run.selected())
  assert set(groups) == {'npr-sonic-'+str(s) for s in (3.8, 4, 4.2, 4.4, 4.6, 4.8, 5)}
  for key, (job, ratio, count, winds, refs) in groups.items():
    parent, _, _, control_winds, members = original[key]
    assert ratio is None and count is None and winds == control_winds and members == refs
    assert [w for w, _ in winds] == [0, 1, 5, 50]
    old = list(run.face.trials.cases(parent[2], parent[4]['atlas']))
    new = list(run.face.trials.cases(job[2], job[4]['atlas']))
    assert len(old) == len(new) == 10
    for (a, first), (b, second) in zip(old, new, strict=True):
      assert a == b and run.face.discharge(first) == run.face.discharge(second)
      case = first.model_dump()
      assert second.case_id == key+'-long-mixed-'+b
      case['case_id'] = second.case_id
      case['march']['max_iterations'] = 60000
      case['march']['mixed_handoff_diameters'] *= 3.
      assert second.model_dump() == case
    ####
  ####
####


def test_the_longer_entrance_does_not_replace_or_duplicate_an_earlier_field(sample):
  raw = viewer.PAGE.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  page = json.loads(raw)
  assert not set(sample).intersection(page['repeats'])
  assert set(sample) == set(page['entrances'])
  assert len(list(_read(viewer.ENTRANCE))) == 28*5
  checks = list(_read(run.TRIALS))
  assert len(checks) == 70
  assert set(Counter(r['original_id'] for r in checks).values()) == {10}
  matrix = list(_read(viewer.COVERAGE/'matrix_v1.csv'))
  ids = set()
  for key, item in sample.items():
    assert page['mixed'][key]['status'] != 'conditional'
    for k in ('source', 'fields', 'status', 'trials'):
      assert page['entrances'][key][k] == item[k]
    ####
    for speed, ctl in item['conditions'].items():
      assert ctl['case_id'] not in ids
      ids.add(ctl['case_id'])
      assert page['mixed'][key]['conditions'][speed]['bulk'] == ctl['bulk']
    ####
    success = all(r['stop'] == run.face.trials.DECAY and not r['caution'] for r in item['trials'])
    assert (item['status'] == 'conditional') == success
    if success:
      assert '0' in item['fields']
    else:
      assert not item['fields']
    ####
  ####
  fields = [f for item in sample.values() for f in item['fields'].values()]
  assert sum(int(r['face_long_attempts']) for r in matrix) == len(ids) == 28
  assert sum(int(r['face_long_outputs']) for r in matrix) == len(fields)
  assert sum(int(r['face_long_cells']) for r in matrix) == sum(f['complete_cells'] for f in fields)
  ledger = json.loads((viewer.COVERAGE/'sonic_entrance_meshes_v1.json').read_bytes())
  assert ledger['data_sha256'] == sha256(raw).hexdigest()
  assert ledger['fields'] == len(fields) and ledger['withheld'] == 28-len(fields)
  assert ledger['cells'] == sum(f['complete_cells'] for f in fields)
  assert ledger['shared_faces'] == 2*(ledger['cells']-len(fields))
  assert ledger['files'] == 4*len(fields)
  assert all(v['peak'] <= .005 for v in ledger['volumes'].values())
####


def test_each_face_replays_on_the_registered_wind_and_reference_grid(sample):
  faces = defaultdict(list)
  selected = {p['case_id'] for case in sample.values() for p in case['fields'].values()}
  for r in (*_read(run.TRANSFERS), *_read(contact.TRANSFERS), *_read(transfer.TRANSFERS)):
    assert max(float(r[k]) for k in run.face.mixed.gas.BALANCES) <= 1.e-8
    if r['case_id'] in selected:
      faces[r['case_id']].append(r)
    ####
  ####
  for item in sample.values():
    for point in item['fields'].values():
      name = point['case_id']
      chain = faces.pop(name)
      assert len(chain) == point['complete_cells']
      assert float(chain[-1]['end_m']) == point['shock_end_m']
      assert [int(r['weak_count']) for r in chain[-2:]] == [1, 2]
      for i, (face, cycle) in enumerate(zip(chain, point['cycles'], strict=True)):
        assert face['source_digest_sha256'] == point['input_digest_sha256']
        assert face['reference_id'] == point['guide_id']
        assert float(face['start_m']) == cycle[0] and float(face['end_m']) == cycle[1][0]
        if i:
          assert chain[i-1]['end_m'] == face['start_m']
          assert chain[i-1]['outlet_station'] == face['inlet_station']
        ####
      ####
    ####
  ####
  assert not faces
####
