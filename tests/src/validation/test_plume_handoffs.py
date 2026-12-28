"""Exercise the full plume CSV audit and deliberately damage individual handoffs."""

from __future__ import annotations

from copy import deepcopy

import pytest

from scripts import validate_plume_handoffs as transfers
from scripts.coverage_matrix import csv_text


def test_every_published_region_requires_the_same_pressure_decision_and_input():
  row = dict(guide_case_id='nozzle', guide_result='bulk', guide_input_digest_sha256='first',
             guide_selected_digest_sha256='second', trial_flux_error_bound=1.e-11,
             stop_384=transfers.DECAY, stop_512='axial-sonic-limit', stop_1024='axial-sonic-limit')
  trials = [dict(case_id='nozzle', rings=n, input_digest_sha256='first', stop=row[f'stop_{n}'],
                 verification_flux_error_bound='2e-11') for n in transfers.fine.FINE]
  sizes = [dict(case_id='nozzle', at_least=str(level), route='bulk', fine_pressure='lost-on-refinement',
                stop_384=row['stop_384'], stop_512=row['stop_512'], stop_1024=row['stop_1024'],
                input_digest_sha256='second',
                source_digest_sha256='second', complete_cells='', shock_end_m='', **dict.fromkeys(transfers.SPREAD, ''))
           for level in transfers.LEVELS]
  assert transfers.confirm([row], trials, sizes)[0]['guide_trial_flux_error_bound'] == 2.e-11
  with pytest.raises(ValueError, match='Missing fine trial'):
    transfers.confirm([row], trials[:1], sizes)
  ####
  with pytest.raises(ValueError, match='Missing audited plume size'):
    transfers.confirm([row], trials, sizes[:-1])
  ####
  with pytest.raises(ValueError, match='Inconsistent fine trial'):
    transfers.confirm([row], [*trials, trials[1]], sizes)
  ####
  for item in ({'complete_cells': '16'}, {'stop_512': transfers.DECAY}, {'stop_1024': transfers.DECAY}, {'decay_earliest_m': '1.3'},
               {'input_digest_sha256': 'first'}, {'at_least': '0.0'}):
    with pytest.raises(ValueError, match='Size and cell audit disagree'):
      transfers.confirm([row], trials, [*sizes[:-1], {**sizes[-1], **item}])
    ####
  ####
####


def test_guide_trains_conserve_through_each_exported_cell():
  inputs = transfers.guide()
  checks = transfers.fine.bind(inputs, transfers.fine.OUTPUT.read_text(encoding='utf-8'))
  with pytest.raises(ValueError, match='only the candidate'):
    list(transfers.reviewed(inputs, {}))
  ####
  rows = transfers.published(inputs, checks)
  assert {r['guide_case_id'] for r in rows} == {r['case_id'] for r in inputs if r['route'] == 'train'}
  assert len(rows) == 1994
  assert sum(r['pressure_trials'] for r in rows) == 13958
  for curved, trains, cells in ((False, 988, 17384), (True, 1006, 17630)):
    selected = [r for r in rows if bool(r['crosswind_mps']) == curved]
    assert len(selected) == trains
    assert sum(r['complete_cells'] for r in selected) == cells
    assert sum(r['internal_handoffs'] for r in selected) == cells-trains
  ####
  assert max(r[k] for r in rows for k in transfers.BALANCES) <= 1.e-11
  assert max(r['trial_flux_error_bound'] for r in rows) <= 1.e-7
  assert all(0. < r['reference_total_pressure_loss'] < 1. for r in rows)
  assert any(r['local_total_pressure_excess_bound'] > 1.e-3 for r in rows)
  assert max(r[k] for r in rows for k in ('csv_flux_error', 'csv_inventory_error')) < transfers.CSV_LIMIT
  assert any(r['guide_result'] == 'bulk' for r in rows)
  for row in rows:
    assert row['guide_pressure_trials'] == 10
    assert row['trial_flux_error_bound'] <= row['guide_trial_flux_error_bound'] <= 1.e-7
    assert row['guide_selected_digest_sha256'] != row['guide_input_digest_sha256']
    if row['stop_384'] == row['stop_512'] == row['stop_1024'] == transfers.DECAY:
      assert row['guide_result'] == 'train'
      assert row['guide_decay_minimum_cells'] <= row['guide_cells'] <= row['guide_decay_maximum_cells']
      assert row['guide_decay_earliest_m'] <= row['shock_end_m'] <= row['guide_decay_latest_m']
      assert row['guide_cells'] == row['guide_internal_handoffs']+1 == row['complete_cells']
    else:
      assert row['guide_result'] == 'bulk'
      assert all(row['guide_'+k] is None for k in transfers.SPREAD)
      assert row['guide_cells'] is None and row['guide_internal_handoffs'] is None
    ####
  ####
  assert csv_text(rows) == transfers.RESULT.read_text(encoding='utf-8')
####


@pytest.fixture(scope='module')
def bend():
  data = next(columns for columns in transfers.trains('gas') if float(columns[0]['crosswind_mps']))
  source = data[0]['case_id']
  selected = next(r for r in transfers.guide() if r['gas_case_id'] == source)
  assert transfers.audit('gas', selected, *data)['added_air_kgps'] > 0.
  return selected, data
####


@pytest.mark.parametrize('field', ['outlet_mixed_kgps', 'outlet_exhaust_kgps', 'outlet_axial_N', 'outlet_transverse_N',
                                   'outlet_energy_W', 'added_air_kgps'])
def test_export_audit_detects_lost_gas_momentum_or_heat(bend, field):
  page, (case, cells, regions, grids) = deepcopy(bend)
  cells[1][field] = str(float(cells[1][field])*1.001)
  with pytest.raises(ValueError, match='Serialized fluxes'):
    transfers.audit('gas', page, case, cells, regions, grids)
  ####
####


@pytest.mark.parametrize('field', ['cell', 'start_m', 'inlet_station', 'inlet_core_width_m',
                                   'reference_inlet_total_pressure_Pa', 'source_digest_sha256'])
def test_a_gap_or_a_mismatched_shared_face_is_not_a_transfer(bend, field):
  page, (case, cells, regions, grids) = deepcopy(bend)
  cells[1][field] = cells[0][field]
  if field == 'source_digest_sha256':
    cells[1][field] = '0'*64
  ####
  with pytest.raises(ValueError, match='Broken pressure-cell handoff'):
    transfers.audit('gas', page, case, cells, regions, grids)
  ####
####


def test_decay_requires_every_grid_and_both_quiet_cycles(bend):
  page, (case, cells, regions, grids) = deepcopy(bend)
  with pytest.raises(ValueError, match='pressure trial'):
    transfers.audit('gas', page, case, cells, regions, grids[:-1])
  ####
  cells[-2]['peak_departure'] = '0.01001'
  with pytest.raises(ValueError, match='weak-cycle'):
    transfers.audit('gas', page, case, cells, regions, grids)
  ####
####


def test_inventories_and_the_flow_must_share_one_geometry(bend):
  page, (case, cells, regions, grids) = deepcopy(bend)
  regions[0]['total_enthalpy_J'] = str(float(regions[0]['total_enthalpy_J'])*1.01)
  with pytest.raises(ValueError, match='reconstruct the core'):
    transfers.audit('gas', page, case, cells, regions, grids)
  ####
  regions[-1]['end_y_m'] = '0.0'
  with pytest.raises(ValueError, match='geometry'):
    transfers.audit('gas', page, case, cells, regions, grids)
  ####
####


def test_conditional_sonic_cells_balance_on_their_own_launch_and_all_ten_trials():
  controls = {c['case_id']: c for c in transfers.guide() if c['train_status'] == 'sonic-exit'}
  rows = list(transfers.sonic_balances(controls.values()))
  assert rows and csv_text(rows) == transfers.SONIC.read_text(encoding='utf-8')
  assert any(r['crosswind_mps'] for r in rows) and any(not r['crosswind_mps'] for r in rows)
  assert len({(r['guide_case_id'], r['sonic_log_density_drop']) for r in rows}) == len(rows)
  for r in rows:
    original = controls[r['guide_case_id']]
    assert original['route'] == 'bulk' and original['complete_cells'] is None
    assert original['input_digest_sha256'] == r['guide_input_digest_sha256'] != r['source_digest_sha256']
    assert r['pressure_trials'] == 10 and r['conditional_launch']
    assert r['complete_cells'] == 1+r['internal_handoffs'] and r['shock_end_m'] > 0.
    assert max(r[k] for k in transfers.BALANCES) <= 1.e-7
    assert max(r['csv_flux_error'], r['csv_inventory_error']) <= transfers.CSV_LIMIT
  ####
  case, cells, regions, grids = next(transfers.trains('sonic_shapes'))
  with pytest.raises(ValueError, match='pressure trial'):
    transfers._pressure(case, grids[:7], conditional=True)
  ####
  controls[case['guide_case_id']]['input_digest_sha256'] = 'exchanged'
  with pytest.raises(ValueError, match='sonic control'):
    list(transfers.sonic_balances(controls.values()))
  ####
####
