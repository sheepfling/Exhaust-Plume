"""Read back every local gas selection and check its parent plume and table."""

from base64 import b64decode
from collections import Counter
from copy import deepcopy
import csv
from dataclasses import asdict
import json
from math import isfinite
import zlib

import pytest

from scripts import coverage_local as local


def _read():
  text = local.OUTPUT.read_text(encoding='utf-8')
  raw = text.split('id="local-data">', 1)[1].split('</script>', 1)[0]
  return json.loads(raw)
####


def _drawing(encoded):
  packet = json.loads(zlib.decompress(b64decode(encoded, validate=True)))
  plot = packet['deltas']
  for coords in (plot[1], *plot[2], *plot[3]):
    assert len(coords)%2 == 0
    for i in range(2, len(coords)):
      coords[i] += coords[i-2]
    ####
  ####
  return plot
####


def test_delta_coding_preserves_curves_holes_and_component_ids():
  outline = [.125, [0, 0, 9, -4, 11, -7], [[0, 0, 8, 2, 8, -2, 0, 0]],
             [[30, -4, 28, -5, 30, -7, 30, -4], [70, 5, 72, 6, 71, -9, 70, 5]], [[1], [1, 2]]]
  for drawing in (outline, outline[:4], [*outline[:3], []]):
    original = deepcopy(drawing)
    assert _drawing(local._encode(drawing)) == original
    assert drawing == original
  ####
####


def _result(data, point):
  selections = {}
  for tag in local.LIMITS:
    if tag not in point['readings']:
      continue
    ####
    values, spans, encoded, pieces = point['readings'][tag]
    metrics = dict(zip(data['columns'], values, strict=True))
    plot = _drawing(encoded) if encoded else None
    parts = [dict(zip(data['columns'], piece, strict=True)) for piece in pieces]
    selections[tag] = dict(tag=tag, metrics=metrics, spans=spans, plot=plot, pockets=parts)
  ####
  assert set(selections) == set(point['readings'])
  return dict(wind=point['wind'], input_sha256=point['input_digest_sha256'], stop=point['stop'], selections=selections)
####


def test_every_local_selection_reproduces_parent_wind_geometry_and_table():
  data = _read()
  assert (data['gamma'], data['temperature_K'], data['release']) == (1.4, 800., False)
  assert data['limits'] == {k: asdict(v) for k, v in local.LIMITS.items()}
  cases = data['settings']
  assert len(cases) == 21*21
  assert all(len({k.split('/')[i] for k in cases}) == 21 for i in range(2))
  counts = Counter()
  with local.TABLE.open(encoding='utf-8') as stream, local.POCKETS.open(encoding='utf-8') as pieces:
    rows, pockets = csv.DictReader(stream), csv.DictReader(pieces)
    for key, label, controls in local.jobs():
      for i, (ctrl, point) in enumerate(zip(controls, cases[key][label], strict=True)):
        result = _result(data, point)
        local._verify(ctrl, result)
        counts[label] += 1
        assert result['wind'] == local.WINDS[i]
        assert point['input'] == ctrl['input']
        assert all(point[k] == ctrl[k] for k in local.ENVELOPE)
        assert data['cell_columns'] == list(local.wind.pairs.COLUMNS)
        assert data['transfer_columns'] == list(local.wind.gas.TRANSFERS)
        assert point['cells'] == ctrl['cells']
        assert len(point['cells']) == (ctrl['complete_cells'] or 0)
        if point['cells']:
          assert point['cells'][0][0] == 0.
          assert point['cells'][-1][1][0] == point['shock_end_m']
          assert [c[2][1] for c in point['cells'][-2:]] == [1, 2]
          assert all(a[1][0] == b[0] for a, b in zip(point['cells'][:-1], point['cells'][1:], strict=True))
        ####
        if ctrl['route'] == 'train':
          assert point['decay_minimum_cells'] <= point['complete_cells'] <= point['decay_maximum_cells']
          assert point['decay_earliest_m'] <= point['shock_end_m'] <= point['decay_latest_m']
        else:
          assert all(point[k] is None for k in local.ENVELOPE[:4])
        ####
        assert point['input']['wind_mps'] == [50.*(i//2), 50.*(i%2), 0.]
        for tag, selection in result['selections'].items():
          row = next(rows)
          assert (row['design']+'/'+row['atmosphere'], row['model'], row['wind']) == (key, label, point['wind'])
          assert row['case_id'] == ctrl['case_id'] and row['input_digest_sha256'] == result['input_sha256']
          assert row['selection'] == tag and row['production_claim_allowed'] == 'False'
          volumes = selection['pockets'] or ([selection['metrics']] if selection['spans'] else [])
          assert int(row['components']) == len(volumes)
          for n, piece in enumerate(volumes, 1):
            tab = next(pockets)
            assert int(tab['component']) == n
            for k in ('model', 'case_id', 'input_digest_sha256', 'selection', 'wind', 'production_claim_allowed'):
              assert tab[k] == row[k]
            ####
            for k, v in piece.items():
              assert tab[k] == ('' if v is None else str(v))
            ####
          ####
          for name, value in selection['metrics'].items():
            if value is None or isinstance(value, bool):
              assert row[name] == ('' if value is None else str(value))
            else:
              assert isfinite(value) and value == float(row[name])
            ####
          ####
          counts['rows'] += 1
          counts['gaps'] += int(len(selection['spans']) > 1)
          counts['empty'] += int(not selection['spans'])
        ####
      ####
    ####
    assert next(rows, None) is None and next(pockets, None) is None
  ####
  variants = local.inlets.read_study()
  assert counts['standard'] == 1548
  expected = Counter()
  for key, v in variants.items():
    label = v['model']
    amount = 4 if v['status'] == 'conditional' else 2
    assert len(cases[key][label]) == amount
    expected[label] += amount
  ####
  for label, amount in expected.items():
    assert counts[label] == amount
  ####
  total = 1548+sum(expected.values())
  assert sum(len(points) for choice in cases.values() for points in choice.values()) == total
  assert {k for k, v in cases.items() if 'extended' in v} == {'cone-9-15/pa-10000', 'cone-4-15/alt-10'}
  assert counts['rows'] == total*9-21*5
  assert counts['gaps'] > 0 and counts['empty'] > 0
####


def test_local_comparison_retains_real_gaps_empty_selections_and_vacuum_limits():
  data = _read()
  cases = data['settings']
  example = _result(data, cases['round-9-0/under']['standard'][0])['selections']['pressure']
  assert len(example['pockets']) == 23 and len(example['spans']) == 13
  with pytest.raises(ValueError, match='Incomplete component ownership'):
    local._check_pockets(dict(example, pockets=example['pockets'][:-1]))
  ####
  pressure = cases['round-4-0/pa-101325']
  ambient = _result(data, pressure['standard'][1])['selections']['compression']
  mixed = _result(data, pressure['mixed'][1])['selections']['compression']
  assert not ambient['spans'] and ambient['metrics']['end_m'] is None
  assert len(mixed['spans']) == 8 and mixed['metrics']['end_m'] == pytest.approx(2.2, abs=.01)
  assert 0 < mixed['metrics']['occupied_path_m'] < mixed['metrics']['end_m']
  for k, group in cases.items():
    if k.endswith('/vacuum'):
      assert list(group) == ['standard'] and len(group['standard']) == 1
      field = group['standard'][0]
      assert not field['ambient_Pa'] and field['route'] == 'free'
      assert set(field['readings']) == set(local.LIMITS).difference(local.RELATIVE)
    ####
  ####
####


def test_local_replay_refuses_changed_state_totals_and_impossible_intervals():
  data = _read()
  key, label, controls = next(local.jobs())
  field = _result(data, data['settings'][key][label][0])
  ctrl = controls[0]
  with pytest.raises(ValueError, match='Wrong gas selections'):
    local._verify(ctrl, dict(field, input_sha256='0'*64))
  ####
  bad = deepcopy(field)
  bad['selections']['whole']['metrics']['volume_m3'] *= .99
  with pytest.raises(ValueError, match='Changed whole volume'):
    local._verify(ctrl, bad)
  ####
  bad = deepcopy(field)
  bad['selections']['whole']['spans'][0][0] = -1
  with pytest.raises(ValueError, match='Invalid volume'):
    local._verify(ctrl, bad)
  ####
####


def test_local_cell_overlays_require_continuous_paths_and_the_original_inventory():
  field = local.wind.read_study()['round-9-0/under']['fields'][1]
  cuts = local._cell_data(field)
  assert len(cuts) == field['complete_cells'] == 14
  assert cuts[0][0] == 0. and cuts[-1][1][0] == field['shock_end_m']
  for a, b in zip(cuts, cuts[1:]):
    assert a[1][0] == b[0]
  ####
  with pytest.raises(ValueError, match='Missing pressure boundaries'):
    local._cell_data(dict(field, cell_transfers=field['cell_transfers'][:-1]))
  ####
  bad = deepcopy(field)
  bad['cycles'][1][0] += 1.e-5
  with pytest.raises(ValueError, match='Mismatched pressure transfer'):
    local._cell_data(bad)
  ####
  bad = deepcopy(field)
  bad['cell_transfers'][2][0] *= .99
  with pytest.raises(ValueError, match='Mismatched pressure transfer'):
    local._cell_data(bad)
  ####
####
