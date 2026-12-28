"""Offline 3D comparisons must include exactly the matching connected gas."""

from base64 import b64decode
from copy import deepcopy
import json
from pathlib import Path
from struct import unpack_from
import zlib

import pytest

from scripts import coverage_pockets as book


def _contents(page):
  return json.loads(page.split('const viewer=', 1)[1].rsplit(',data=', 1)[1].split(';\nconst $=', 1)[0])
####


@pytest.mark.parametrize('key', ['round-4-0/pa-101325', 'round-9-0/vacuum'])
def test_generated_pockets_use_the_same_wind_input_and_exact_glb(key):
  job = next(j for j in book.local.jobs() if j[:2] == (key, 'standard'))
  original = list(book.evaluate(job[2], 12))
  page = book.render(job, iter(original))
  data = _contents(page)
  assert data['setting'] == key and data['production_claim_allowed'] is False
  assert 'src="http' not in page
  assert set(data['winds']) == set(book.local.WINDS[:len(job[2])])
  replay = iter(original)
  for wind, source in zip(book.local.WINDS[:len(job[2])], job[2], strict=True):
    row = data['winds'][wind]
    assert row['input'] == source['input']
    assert row['input_sha256'] == source['input_digest_sha256']
    choices = row['selections']
    for tag in book.local.LIMITS:
      if tag in book.local.RELATIVE and not source['ambient_Pa']:
        assert tag not in choices
        continue
      ####
      report, raw = next(replay)
      sel = choices[tag]
      assert sel['count'] == len(report['components'])
      assert sel['measures']['volume_m3'] == report['summary']['volume_m3']
      if sel['asset'] is None:
        assert not sel['count'] and raw is None
        continue
      ####
      blob = zlib.decompress(b64decode(sel['asset'], validate=True))
      assert blob == raw
      size, = unpack_from('<I', blob, 12)
      header = json.loads(blob[20:20+size])
      assert len(header['meshes']) == sel['count']
      assert header['scenes'][0]['extras']['wind_mps'] == source['input']['wind_mps']
    ####
  ####
  assert next(replay, None) is None
  report, blob = original[0]
  with pytest.raises(ValueError, match='Mismatched gas selection'):
    book._encode(job[2][0], 'mach', report, blob)
  ####
  changed = deepcopy(report)
  changed['components'][0]['gas_mass_kg'] *= 2.
  with pytest.raises(ValueError, match='Changed pocket measurements'):
    book._encode(job[2][0], 'whole', changed, blob)
  ####
####


FIXTURE = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'


@pytest.mark.parametrize(('vehicle', 'speed', 'open_ten', 'cut_train'), [
  (20., 40., False, False), (30., 30., False, False), (0., 120., True, True),
])
def test_moving_pockets_share_the_direction_sweep_and_preserve_cuts(tmp_path, vehicle, speed, open_ten, cut_train):
  _, case = book.sweep.read_case(FIXTURE, [16, 24])
  config = tmp_path/'case.json'
  config.write_text(case.model_dump_json(), encoding='utf-8')
  output = tmp_path/'pockets.html'
  args = ['--config', str(config), '--vehicle-speed', str(vehicle), '--wind-speed', str(speed),
          '--ring-segments', '10', '--output', str(output)]
  book.main(args)
  data = _contents(output.read_text(encoding='utf-8'))
  assert data['vehicle_mps'] == vehicle and data['wind_mps'] == speed
  assert not data['production_claim_allowed']
  fields = data['winds']
  assert set(fields) == {'ahead', 'across', 'behind', 'calm'}
  assert fields['calm']['input']['wind_mps'] == [vehicle, 0., 0.]
  assert fields['ahead']['input']['wind_mps'] == [vehicle+speed, 0., 0.]
  assert fields['across']['input']['wind_mps'] == [vehicle, speed, 0.]
  assert fields['behind']['input']['wind_mps'] == [vehicle-speed, 0., 0.]
  for key, field in fields.items():
    frame = data['bearings'][key]
    assert frame['relative_mps'] == field['input']['wind_mps']
    assert frame['status'] == field['stop']
    opposed = key == 'behind' and speed > vehicle
    assert field['forward_only'] is opposed
    assert (field['plume_end_m'] is None) is opposed
    assert field['pressure_trials'] == 2
    assert set(field['selections']) == set(book.local.LIMITS)
    region = field['selections']['exhaust']
    assert region['reaches_edge'] is (opposed and open_ten)
    blob = zlib.decompress(b64decode(region['asset'], validate=True))
    size, = unpack_from('<I', blob, 12)
    meta = json.loads(blob[20:20+size])['scenes'][0]['extras']
    assert meta['source_digest_sha256'] == field['input_sha256']
    assert meta['completed_cells'] == field['cells'] and meta['shock_end_m'] == field['shock_end_m']
    assert meta['plume_end_m'] == field['plume_end_m']
    assert meta['selection'] == region['measures']
  ####
  opposed = fields['behind']
  if cut_train:
    assert 0 < opposed['cells'] < fields['calm']['cells']
    assert opposed['censored_pressure_trials'] == 2 and opposed['shock_end_m'] is None
    assert opposed['decay_earliest_m'] is opposed['decay_latest_m'] is None
    assert opposed['selections']['exhaust']['measures']['end_m'] == opposed['selections']['whole']['measures']['end_m']
  else:
    assert opposed['shock_end_m'] > 0 and opposed['censored_pressure_trials'] == 0
    assert opposed['selections']['exhaust']['measures']['end_m'] < opposed['selections']['whole']['measures']['end_m']
  ####
####


def test_unsupported_direction_keeps_its_status_without_a_solid():
  _, case = book.sweep.read_case(FIXTURE, [16, 24])
  data = _contents(book.moving('control', 'custom', case, 0., 1750., 8))
  assert set(data['bearings']) == {'calm', 'ahead', 'across', 'behind'}
  assert data['bearings']['ahead']['status'] == 'outside-coflow-range'
  assert data['bearings']['behind']['status'] == 'no-forward-range'
  assert 'calm' in data['winds'] and {'ahead', 'behind'}.isdisjoint(data['winds'])
  for vehicle, speed in ((0., 0.), (-1., 50.), (0., float('nan'))):
    with pytest.raises(ValueError, match='speed'):
      book.moving('control', 'custom', case, vehicle, speed, 8)
    ####
  ####
####
