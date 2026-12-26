"""Independent native ring and volume checks for the region gas summaries."""

import csv
from dataclasses import replace
import json
from math import pi
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.plume.full_plume import _couple
from exhaust_plume.products._visual_full import export_full, full_record
from exhaust_plume.products.full_regions import (
  FullPlumeCase, _chord_bounds, dimensions, radial_edges, sample_sr, solve_full_plume, state_ranges,
)
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_inventory import inventory_to_stations, spatial_inventory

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
  tol = 2.e-8*total['maximum_diameter_m']
  for row in rows:
    lo, hi = np.asarray(row['bounds_min_m']), np.asarray(row['bounds_max_m'])
    assert np.all(hi > lo)
    assert np.all(lo >= np.asarray(total['bounds_min_m'])-tol)
    assert np.all(hi <= np.asarray(total['bounds_max_m'])+tol)
    assert np.all(lo-tol <= row['end_center_m']) and np.all(hi+tol >= row['end_center_m'])
    if flow.case.wind_speed == 0.:
      assert lo[0] == pytest.approx(row['start_m']) and hi[0] == pytest.approx(row['end_m'])
      assert np.allclose(hi[1:], .5*row['maximum_diameter_m']) and np.allclose(lo[1:], -hi[1:])
    ####
  ####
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


def test_disconnected_turning_rims_bound_extrema_between_samples():
  # Even when each chord is monotone in orientation, the product of a
  # growing radius and a shrinking projection can peak between its ends.
  a = np.array(((0., 0., 0., .01, 1., 0., 0.), (1., -3., 4., 2., .6, -.48, .64)))
  b = np.array(((1., -3., 4., 2., .6, -.48, .64), (1., -3., 4., .2, 0., -.6, .8)))
  left, right = _chord_bounds(a, b)
  t = np.linspace(0., 1., 8193)[:, None, None]
  data = ((1-t)*a+t*b).reshape(-1, 7)
  unit = data[:, 4:]/np.linalg.norm(data[:, 4:], axis=1)[:, None]
  extent = data[:, 3:4]*np.sqrt(np.maximum(0., 1.-unit**2))
  low, high = (data[:, :3]-extent).min(axis=0), (data[:, :3]+extent).max(axis=0)
  assert np.all(low >= np.asarray(left)-1.e-12) and np.all(high <= np.asarray(right)+1.e-12)
  assert np.allclose(left, low, atol=2.e-7, rtol=0.) and np.allclose(right, high, atol=2.e-7, rtol=0.)
  assert right[0] > 1.+2.*.8
####


@pytest.mark.parametrize('profile', ['aligned', 'uniform'])
def test_station_inventory_reproduces_separately_cropped_cores_and_layers(profile):
  case = _case()
  if profile == 'aligned':
    case = case.with_concentration_edges((.5, .1, .05, .01))
  else:
    case = case.model_copy(update={'profile': None})
  ####
  flow = solve_full_plume(case)
  assert flow.core.route == 'train' and flow.core.sections is not None
  n = len(flow.sections.arc_m)
  m = int(np.flatnonzero(flow.sections.core_radius_m == 0.)[0])
  event = .5*np.log1p(flow.sections.entrained_kgps[-1]/flow.core.source.mass_flow_kgps)
  g = _couple(case, flow.core, extra_dilutions=(event, event))
  q = np.log1p(g.sections.entrained_kgps/g.core.source.mass_flow_kgps)
  assert np.count_nonzero(abs(q-event) < 1.e-10) == 1
  assert g.end_m == pytest.approx(flow.end_m) and g.extent_driver == flow.extent_driver
  assert g.shock_end_m == flow.shock_end_m and g.audit.maximum_error < 1.e-10
  cuts = (n-1, 1, m//2, m, m+1, m, (m+n)//2)
  cumulative = inventory_to_stations(flow, cuts)
  assert list(cumulative) == sorted(set(cuts))

  def prefix(group, k):
    return replace(group, **{name: values[:k+1] for name, values in vars(group).items()})
  ####

  for k, summary in cumulative.items():
    part = replace(flow, sections=prefix(flow.sections, k), profile=prefix(flow.profile, k) if flow.profile else None)
    ref = spatial_inventory(part).regions[0]
    assert ref['part'] == 'retained'
    for field in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      assert summary[field] == pytest.approx(ref[field], rel=1.e-11)
    ####
    for name, stats in summary['fields'].items():
      np.testing.assert_allclose(stats, ref['fields'][name], rtol=1.e-11)
    ####
  ####
  for invalid in ((), (0,), (n,), (-1,), (True,), (2.5,)):
    with pytest.raises(ValueError, match='station intervals'):
      inventory_to_stations(flow, invalid)
    ####
  ####
  for q in (-1., np.nan, np.inf):
    with pytest.raises(ValueError, match='log mass'):
      _couple(case, flow.core, extra_dilutions=(q,))
    ####
  ####
####
