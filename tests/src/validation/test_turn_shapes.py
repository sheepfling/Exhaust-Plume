"""A bend assumption must remain visible from the original verdict through its 3D regions."""

from __future__ import annotations

import csv
import json

import numpy as np
import pytest

from exhaust_plume.contracts import canonical_digest
from scripts import coverage_bends as bends, coverage_turn_shapes as turns
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import trial_case
from scripts.coverage_sections import decode_sections


def _rows(name):
  with (COVERAGE/f'turn_shapes_{name}_v1.csv').open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


@pytest.fixture(scope='module')
def withheld():
  return {row['case_id']: row for row in turns.cases()}
####


def test_every_rejection_retains_three_explicit_alternatives_and_four_grid_checks(withheld):
  grids, entries = iter(_rows('grids')), iter(_rows('cases'))
  visited, pairs = set(), set()
  with (COVERAGE/'turn_shapes.html').open(encoding='utf-8') as stream:
    header = next(line for line in stream if 'id="gas-data">' in line)
    meta = json.loads(header.split('id="gas-data">')[1].split(',"records":[')[0]+'}')['meta']
    assert meta['conditional'] and meta['supplementary'] and meta['originals'] == len(withheld)
    assert meta['bends'] == list(bends.RADII) and meta['primary'] == bends.PRIMARY
    for line in stream:
      if not line.startswith('{'):
        break
      ####
      item = json.loads(line.rstrip().removesuffix(','))
      info = dict(zip(meta['layout'], item['values'], strict=True))
      name, limit = info['original_case_id'], info['minimum_bend_radii']
      original = withheld[name]
      assert original['route'] == 'rejected' and not original['regions'] and not original['wind_coupled']
      assert original['input_digest_sha256'] == info['original_input_sha256']
      assert item['existing'] == (name if limit == bends.PRIMARY else None)
      assert (name, limit) not in visited
      visited.add((name, limit))
      assert (item['condition'], info['crosswind_mps'], limit) not in pairs
      pairs.add((item['condition'], info['crosswind_mps'], limit))
      case = next(entries)
      assert case['conditional_geometry'] == 'True' and case['production_allowed'] == 'no'
      assert name == case['guide_case_id'] == case['original_case_id']
      assert info['case_id'] == case['case_id'] == item['anchor'] != name
      assert info['route'] == 'subsonic' and info['shock_end_m'] == info['complete_cells'] == 0
      assert not item['cells'] and not item['trials'] and item['recovery'] and info['wind_coupled']
      seed = turns._input(original).with_bend_limit(limit)
      for trial in turns.CHECKS:
        cfg, grid = trial_case(seed, *trial), next(grids)
        assert (grid['family'], int(grid['rings']), int(grid['tail_stations'])) == trial
        assert grid['case_id'] == cfg.case_id and name == grid['original_case_id']
        assert grid['input_sha256'] == canonical_digest(cfg)
        assert float(grid['maximum_turn_ratio'])*limit <= 1.+1.e-7
        assert float(grid['maximum_flux_error_bound']) <= 1.e-7
        assert 0. < float(grid['minimum_uptake_ratio']) <= 1.
      ####
      assert grid['input_sha256'] == info['input_digest_sha256'] == case['source_digest_sha256']
      assert turns.gas._restore(meta['bases'][item['anchor']], info) == cfg.model_dump(mode='json')
      assert float(case['plume_end_m']) == float(grid['path_m']) == item['readings']['all'][0][0]
      assert info['upstream_m'] == float(grid['upstream_m']) >= 0.
      assert set(item['portions']) == {'layer', '0.0', '0.01', '0.05', '0.1', '0.5'}
      sections = decode_sections(item['sections'])
      assert np.all(np.diff(sections[:, :2], axis=0) >= 0.)
      assert np.all(np.diff(sections[:, 3:], axis=1) >= 0.)
    ####
  ####
  assert next(entries, None) is None and next(grids, None) is None
  assert visited == {(k, limit) for k in withheld for limit in bends.RADII}
####


def test_examples_keep_the_source_and_reject_unrelated_or_mislabelled_evidence(withheld):
  name = 'T2-round64-G2-P1-wind-g1.2-t1500'
  row = withheld[name]
  with pytest.raises(ValueError, match='withheld'):
    turns.evaluate(dict(row, status='modeled'))
  ####
  variants = turns.evaluate(row)
  assert [r['sweep'][-1]['upstream_m'] for r in variants] == pytest.approx([.08329187, .020403768, 0.], abs=1.e-7)
  paths = [r['sweep'][-1]['path_m'] for r in variants]
  assert paths[0] < paths[1] < paths[2]
  files = turns.assemble([row], [variants])
  for label, count in [('cases', 3), ('grids', 12), ('regions', 33)]:
    rows = list(csv.DictReader(files[COVERAGE/f'turn_shapes_{label}_v1.csv'].splitlines()))
    assert len(rows) == count
    assert {float(r['minimum_bend_radii']) for r in rows} == set(bends.RADII)
  ####
  with pytest.raises(ValueError, match='grid'):
    turns.assemble([row], [variants[::-1]])
  ####
  with pytest.raises(ValueError, match='regions'):
    turns.assemble([row], [[dict(variants[0], complete_cells=1), *variants[1:]]])
  ####
  variants[0]['sweep'][-1]['input_sha256'] = '0'*64
  with pytest.raises(ValueError, match='grid'):
    turns.assemble([row], [variants])
  ####
####
