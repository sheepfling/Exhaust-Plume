"""Local gas measurements must preserve all radial holes and gaps in the native field."""

from __future__ import annotations

import json
from math import inf
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest

from exhaust_plume.products.full_regions import FullPlumeCase, sample_sr, solve_full_plume
from exhaust_plume.products.plume_inventory import spatial_inventory
from exhaust_plume.products.plume_thresholds import GasLimit, select_gas, selection_svg
from exhaust_plume.products.visual_cli import main

FIXTURE = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'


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
])
def test_thermodynamic_selectors_reassemble_the_native_inventory(changes):
  flow = solve_full_plume(_case(**changes))
  inventory = spatial_inventory(flow)
  total = inventory.regions[0]
  all_gas = select_gas(flow, [GasLimit('density_kgpm3', 'gt', 0)], inventory=inventory)
  selected = all_gas['summary']
  for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg', 'maximum_diameter_m', 'start_m', 'end_m'):
    assert selected[key] == pytest.approx(total[key], rel=1.e-9)
  ####
  for key in ('bounds_min_m', 'bounds_max_m'):
    assert selected[key] == pytest.approx(total[key], abs=total['maximum_diameter_m']*1.e-7)
  ####
  assert all_gas['reaches_retained_edge'] is True
  assert selected['intervals_m'] == [[0., total['end_m']]]
  assert selected['occupied_path_m'] == total['end_m']
  for name, cut in (('temperature_K', 350.), ('mach', 1.), ('pressure_Pa', flow.case.ambient_pressure_Pa)):
    parts = [select_gas(flow, [GasLimit(name, op, cut)], inventory=inventory, geometry=False)['summary']
             for op in ('le', 'gt')]
    for key in ('volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      assert sum(r[key] for r in parts) == pytest.approx(total[key], rel=1.e-11)
    ####
    for field in total['fields']:
      mean = sum(r['fields'][field][1]*r['volume_m3'] for r in parts if r['fields'])/total['volume_m3']
      assert mean == pytest.approx(total['fields'][field][1], rel=1.e-10)
    ####
  ####
  if not flow.case.ambient_pressure_Pa:
    with pytest.raises(ValueError, match='ambient'):
      select_gas(flow, [GasLimit('pressure_ratio', 'ge', 1.)], inventory=inventory)
    ####
  ####
####


def test_pressure_pockets_keep_disconnected_spans_and_ring_ownership():
  flow = solve_full_plume(_case())
  inventory = spatial_inventory(flow)
  q = select_gas(flow, [GasLimit('pressure_ratio', 'gt', 1.08), GasLimit('mach', 'gt', 1.)], inventory=inventory)
  summary = q['summary']
  assert not q['reaches_retained_edge']
  assert len(summary['intervals_m']) > 1
  assert summary['occupied_path_m'] < summary['end_m']-summary['start_m']
  assert summary['fields']['pressure_Pa'][0] > 1.08*flow.case.ambient_pressure_Pa
  assert summary['fields']['mach'][0] > 1.
  assert all(a < b for a, b in summary['intervals_m'])
  assert all(a[1] < b[0] for a, b in zip(summary['intervals_m'], summary['intervals_m'][1:]))
  rows = q['geometry']['annuli']
  assert any(v[4] > 0. for v in rows)
  for h, phase, first, past, a, b, c, d in rows[::max(1, len(rows)//50)]:
    assert phase == 0 and 0 <= first < past
    s, end = flow.sections.arc_m[h//2:h//2+2]
    state = sample_sr(flow, float(s+(.25+.5*(h%2))*(end-s)), (a+b+c+d)/4.)
    assert state is not None and first <= state.ring < past
    assert state.pressure_Pa > 1.08*flow.case.ambient_pressure_Pa
    assert state.mach > 1.
  ####
  assert ElementTree.fromstring(selection_svg(flow, q)).tag.endswith('svg')
  empty = select_gas(flow, [GasLimit('mach', 'gt', 100.)], inventory=inventory)
  assert empty['summary']['end_m'] is None and not empty['geometry']['annuli']
  assert empty['summary']['volume_m3'] == 0. and empty['summary']['fields'] is None
  assert 'No retained gas' in selection_svg(flow, empty)
####


def test_local_query_cli_annotates_the_exact_input_and_preserves_the_whole_plume(tmp_path):
  cfg = tmp_path/'jet.json'
  cfg.write_text(_case().model_dump_json(), encoding='utf-8')
  out = tmp_path/'out'
  args = ['--full', '--config', str(cfg), '--output-dir', str(out)]
  assert main(args+['--where', 'temperature_excess_K', 'ge', '20', '--where', 'mach', 'lt', '1']) == 0
  record = json.loads((out/'visual_full.json').read_bytes())
  q = json.loads((out/'visual_full_selection.json').read_bytes())
  assert q['input_sha256'] == record['source_digest_sha256']
  assert q['summary'] == record['gas_selection']['summary']
  assert 0. < q['summary']['volume_m3'] < record['inventory'][0]['volume_m3']
  assert q['summary']['fields']['mach'][2] < 1.
  with np.load(out/'visual_full.npz', allow_pickle=False) as native:
    assert np.array_equal(native['arc_m'], np.asarray(q['geometry']['stations'])[:, 0])
  ####
  assert ElementTree.parse(out/'visual_full_selection.svg').getroot().tag.endswith('svg')
  with pytest.raises(SystemExit):
    main(args+['--where', 'mach', 'gt', 'nan'])
  ####
  with pytest.raises(ValueError):
    GasLimit('pressure', 'gt', 1.)
  ####
  with pytest.raises(ValueError):
    GasLimit('temperature_K', 'lt', inf)
  ####
  with pytest.raises(ValueError):
    GasLimit('mach', 'equal', 0.)
  ####
####
