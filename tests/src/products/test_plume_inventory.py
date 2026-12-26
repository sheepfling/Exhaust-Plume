"""Independent native ring and volume checks for the region gas summaries."""

import csv
import json
from math import pi
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.products._visual_full import export_full, full_record
from exhaust_plume.products.full_regions import FullPlumeCase, dimensions, radial_edges, sample_sr, solve_full_plume, state_ranges
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_inventory import spatial_inventory

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT/'fixtures/products/visual_full_v1.json'


def _case(**changes):
  raw = json.loads(FIXTURE.read_bytes())
  raw['march']['rings'] = 16
  raw['verification_rings'] = []
  raw.update(changes)
  return FullPlumeCase.model_validate_json(json.dumps(raw))
####


@pytest.mark.parametrize('changes', [
  {}, {'profile': None}, {'wind_mps': (0., -30., 40.)}, {'wind_mps': (0., 0., 0.)},
  {'wind_mps': (0., 1., 0.), 'ambient_pressure_Pa': 1.e6}, {'extent': {'max_arc_length_m': 2.}},
  {'wind_mps': (0., 0., 0.), 'ambient_pressure_Pa': 0.},
  {'wind_mps': (0., 0., 0.), 'ambient_pressure_Pa': 0., 'extent': {'free_profile': 'angular'}},
  {'geometry': {'family': 'circular-convergent', 'throat': {'area_m2': .01}}},
])
def test_regions_partition_the_same_retained_volume_and_preserve_gas_limits(changes):
  flow = solve_full_plume(_case(**changes))
  levels = concentration_regions(flow, (.1, 1., .01, .016, .5, .05))
  result = spatial_inventory(flow, levels)
  total, *rows = result.regions
  assert total['part'] == 'retained'
  assert total['volume_m3'] == pytest.approx(dimensions(flow.sections).volume_m3, rel=1.e-9)
  assert total['volume_m3'] == pytest.approx(result.core_volume_m3.sum()+result.layer_volume_m3.sum())
  assert not result.core_volume_m3.flags.writeable and not result.layer_volume_m3.flags.writeable
  for key, (lo, hi) in state_ranges(flow).items():
    assert total['fields'][key][::2] == pytest.approx((lo, hi))
  ####
  by_phase = [r for r in rows if r['part'] in ('core', 'layer')]
  bands = [r for r in rows if r['part'] == 'band']
  for parts in (by_phase, bands):
    for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      assert sum(r[key] for r in parts) == pytest.approx(total[key], rel=1.e-12)
    ####
    for key, (lo, mean, hi) in total['fields'].items():
      assert min(r['fields'][key][0] for r in parts) == lo
      assert max(r['fields'][key][2] for r in parts) == hi
      weighted = sum(r['fields'][key][1]*r['volume_m3'] for r in parts)/total['volume_m3']
      assert mean == pytest.approx(weighted, rel=1.e-12)
    ####
  ####
  for row in bands:
    lo, mean, hi = row['fields']['exhaust_fraction']
    assert row['minimum']-1.e-13 <= lo <= mean+1.e-13 and mean <= hi+1.e-13
    if row['below'] is not None:
      assert hi < row['below']
    ####
  ####
  for level in levels:
    if level.volume_m3 == 0:
      continue
    ####
    row, = [r for r in rows if r['part'] == 'minimum' and r['minimum'] == level.mass_fraction]
    assert row['volume_m3'] == pytest.approx(level.volume_m3, rel=1.e-9)
    assert row['maximum_diameter_m'] == pytest.approx(level.maximum_diameter_m)
    assert row['end_m'] == level.last_arc_m
    assert row['exhaust_mass_kg'] == pytest.approx(sum(r['exhaust_mass_kg'] for r in bands if r['minimum'] >= level.mass_fraction))
    assert row['fields']['exhaust_fraction'][0] >= level.mass_fraction-1.e-13
  ####
  assert len([r for r in rows if r['part'] == 'cell']) == flow.completed_cells
  if flow.end_m is None:
    assert full_record(flow)['plume_end_m'] is None
  ####
####


def test_each_straight_shell_matches_analytic_frusta_and_joint_cell_ownership():
  flow = solve_full_plume(_case(wind_mps=(0., 0., 0.)))
  inv = spatial_inventory(flow)
  s = flow.sections
  wall = radial_edges(flow)
  assert flow.completed_cells >= 3
  for edges, measured in (
    (np.column_stack((np.zeros(len(wall)), wall)), inv.core_volume_m3),
    (np.column_stack((s.core_radius_m, flow.profile.outer_radius_m)), inv.layer_volume_m3),
  ):
    expected = np.zeros_like(measured)
    for j, (a, b) in enumerate(zip(edges, edges[1:], strict=False)):
      mid = (a+b)/2
      for k, left, right in ((j, a, mid), (j+1, mid, b)):
        v = pi*(s.arc_m[j+1]-s.arc_m[j])/6*np.diff(left*left+left*right+right*right)
        owner = k if edges[k, -1] > edges[k, 0] else 2*j+1-k
        expected[owner] += v
      ####
    ####
    np.testing.assert_allclose(measured, expected, atol=1.e-14, rtol=1.e-9)
  ####
  cell = [r for r in inv.regions if r['part'] == 'cell']
  assert sum(r['volume_m3'] for r in cell) == pytest.approx(inv.core_volume_m3.sum(), rel=1.e-12)
  for row, ref in zip(cell, flow.core.cells, strict=True):
    assert row['start_m'] == s.arc_m[ref.start_station]
    assert row['end_m'] == s.arc_m[ref.end_station]
    assert row['exhaust_mass_kg'] == row['gas_mass_kg']
    assert row['fields']['exhaust_fraction'] == (1., 1., 1.)
    x = (row['start_m']+row['end_m'])/2
    point = sample_sr(flow, x, 0.)
    assert point.cell == row['cell']
    low, _, high = row['fields']['temperature_K']
    assert low <= point.temperature_K <= high
  ####
####


def test_inventory_files_reconstruct_mass_and_volume_weighting_from_native_states(tmp_path):
  path = tmp_path/'config.json'
  path.write_text(_case().model_dump_json(), encoding='utf-8')
  out = tmp_path/'output'
  paths = export_full(path, out, preview=False, minimum_exhaust=.075)
  assert out/'visual_full_regions.csv' in paths
  with (out/'visual_full_regions.csv').open(newline='') as stream:
    rows = list(csv.DictReader(stream))
  ####
  report = json.loads((out/'visual_full.json').read_bytes())
  assert len(rows) == len(report['inventory'])
  select, = [r for r in rows if r['part'] == 'minimum' and r['at_least'] == '0.075']
  assert select['source_digest_sha256'] == report['source_digest_sha256']
  with np.load(out/'visual_full.npz', allow_pickle=False) as data:
    pure = data['core_volume_m3']
    mixed = data['layer_volume_m3']*(data['mixed_exhaust_fraction'] >= .075)
    gas = pure*data['core_density_kgpm3']
    air_jet = mixed*data['mixed_density_kgpm3']
    volume = pure.sum()+mixed.sum()
    assert volume == pytest.approx(float(select['volume_m3']))
    assert gas.sum()+air_jet.sum() == pytest.approx(float(select['gas_mass_kg']))
    assert gas.sum()+(air_jet*data['mixed_exhaust_fraction']).sum() == pytest.approx(float(select['exhaust_mass_kg']))
    temp = (pure*data['core_static_temperature_K']).sum()+(mixed*data['mixed_temperature_K']).sum()
    assert temp/volume == pytest.approx(float(select['volume_mean_temperature_K']))
  ####
  empty = solve_full_plume(_case(extent={'max_arc_length_m': 1.e-12}))
  assert spatial_inventory(empty).regions == () and not full_record(empty)['inventory']
####
