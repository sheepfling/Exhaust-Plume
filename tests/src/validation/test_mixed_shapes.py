"""The optional pressure calculation has its own evidence and cannot upgrade a primary case."""

import csv
from hashlib import sha256
import json
from math import isclose, sqrt

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import coverage_mixed as mixed
from scripts import coverage_pairs as pairs
from scripts import export_plume_regions as archive
from scripts import mixed_trials as t


@pytest.fixture(scope='module')
def plan():
  return t.protocol()
####


@pytest.fixture(scope='module')
def atlas():
  return mixed.read_study()['launches']
####


def test_launch_selection_and_identical_physical_length_across_resolutions(plan):
  selected = {}
  for _, _, source, scale, _ in mixed.launches(plan):
    nozzle = discharge(source)
    assert source.case_id not in selected and source.march.rings == 64 and nozzle.branch == 'supersonic'
    ratio = nozzle.pressure_Pa/source.ambient_pressure_Pa
    assert .25 <= ratio <= 4. and (abs(ratio-1.) > 1.e-10 or source.lip_slope > 0.)
    assert source.ambient_knudsen <= source.knudsen_limit
    assert scale == max(1, round(sqrt(nozzle.mach**2-1.)))
    cases = dict(t.cases(source, plan['atlas'], scale))
    selected[source.case_id] = cases
    assert len(cases) == len({canonical_digest(v) for v in cases.values()}) == 10
    for name, cfg in cases.items():
      m = cfg.march
      assert not cfg.verification_rings and cfg.geometry == source.geometry
      assert m.mixed_handoff_diameters == (1.5 if name == 'late' else 1.)*scale
      assert m.buffer_diameters == (1. if name == 'long-buffer' else .5)*scale
      assert m.axial_refinement == (2. if name == 'axial' else 1.)/scale
      assert m.cfl == (.275 if name == 'march-step' else .55)
      assert m.rings == (int(name.split('-')[1]) if name.startswith('radial-') else 16)
    ####
  ####
  assert len(selected) == 125
  assert 'T2-A1-G2-P1' in selected and 'T2-A2-G2-matched' not in selected
####


def test_compare_a_fresh_pressure_field_and_both_winds(plan, atlas):
  _, _, source, scale, _ = next(mixed.launches(plan))
  label, cfg = next(t.cases(source, plan['atlas'], scale))
  answer, core = t.pressure(cfg, plan)
  assert core and core.route == 'train'
  result = mixed.pressure_row(source, label, cfg, answer, plan)
  assert result == atlas[source.case_id]['trials'][0]
  assert result['still_decay_m'] > result['wind_decay_m'] > 0.
  with pytest.raises(ValueError, match='different source'):
    mixed.pressure_row(source, label, cfg, dict(answer, input_sha256='other'), plan)
  ####
  with pytest.raises(ValueError, match='coupled pressure'):
    mixed.pressure_row(source, label, cfg, dict(answer, path_m=answer['path_m'][::-1]), plan)
  ####
  with pytest.raises(ValueError, match='Invalid pressure'):
    mixed.pressure_row(source, label, cfg, dict(answer, grid=dict(answer['grid'], maximum_flux_error=.001)), plan)
  ####
  refused = {k: v for k, v in answer.items() if k in ('input_sha256', 'settings')}
  record = mixed.pressure_row(source, label, cfg, dict(refused, stop='outlet-check',
                              reason='Need forward flow and a supersonic handoff'), plan)
  assert record['completed_cycles'] is record['still_decay_m'] is record['wind_decay_m'] is None
####


def test_no_geometry_without_all_trials_and_a_safe_local_pressure(plan, atlas):
  anchor = atlas['T2-A1-G2-P1']
  results = {v['trial']: v for v in anchor['trials']}
  assert mixed.admitted(results, plan['atlas']) == 'conditional'
  incomplete = {k: v for k, v in results.items() if k != 'march-step'}
  with pytest.raises(ValueError, match='Incomplete'):
    mixed.admitted(incomplete, plan['atlas'])
  ####
  for name, value in results.items():
    gain = dict(value, caution=True, local_stagnation_excess=.0101)
    assert mixed.admitted({**results, name: gain}, plan['atlas']) == 'local-pressure-gain'
    stopped = dict(value, stop='axial-sonic-limit')
    assert mixed.admitted({**results, name: stopped}, plan['atlas']) == 'incomplete-pressure'
  ####
  for case in atlas.values():
    if case['status'] != 'conditional':
      assert not case['fields']
      continue
    ####
    assert all(r['stop'] == t.DECAY and not r['caution'] for r in case['trials'])
    for trial in case['trials']:
      assert trial['maximum_flux_error'] <= 1.e-8 and trial['local_enthalpy_error'] <= 1.e-10
      assert trial['minimum_outgoing_axial_mach'] > 1.001 and trial['stationary_residual'] <= 1.e-8
      assert trial['maximum_cycle_change'] <= 1.e-7 and trial['local_stagnation_excess'] <= .01
      assert trial['still_decay_m'] > trial['wind_decay_m'] > 0.
    ####
  ####
####


def test_pressure_rows_and_each_gas_transfer_belong_to_their_fields(atlas):
  with mixed.PRESSURE.open(encoding='utf-8') as stream:
    rows = list(csv.DictReader(stream))
  ####
  expected = [row for case in atlas.values() for row in case['trials']]
  assert len(rows) == len(expected) == 1250
  assert mixed.csv_text(expected) == mixed.PRESSURE.read_text(encoding='utf-8')
  fields = {f['case_id']: f for case in atlas.values() for f in case['fields'].values()}
  with mixed.REGIONS.open(encoding='utf-8') as stream:
    regions = list(csv.DictReader(stream))
  ####
  with mixed.TRANSFERS.open(encoding='utf-8') as stream:
    handoffs = list(csv.DictReader(stream))
  ####
  assert len(fields) == sum(len(c['fields']) for c in atlas.values())
  assert {r['case_id'] for r in regions} == {r['case_id'] for r in handoffs} == set(fields)
  assert len(handoffs) == sum(c['complete_cells'] for c in fields.values())
  assert len(regions) == len(handoffs)+12*len(fields)
  for row in regions+handoffs:
    case = fields[row['case_id']]
    assert case['guide_id'] == row['reference_id'] and row['production_allowed'] == 'no'
    assert float(row['wind_mps']) == case['crosswind_mps']
    assert case['input_digest_sha256'] == row['source_digest_sha256']
  ####
  for row in handoffs:
    case = fields[row['case_id']]
    index = int(row['cell'])-1
    begin, values, peak, count = case['cycles'][index]
    assert begin == float(row['start_m']) and values[0] == float(row['end_m'])
    assert [float(row[k]) for k in mixed.gas.TRANSFERS] == case['cell_transfers'][index]
    assert float(row['peak_departure']) == peak and int(row['weak_count']) == count
    assert max(float(row[k]) for k in mixed.gas.BALANCES) <= 1.e-8
  ####
####


def test_both_partitions_have_the_same_gas_and_every_boundary_is_identical(atlas):
  for study in atlas.values():
    for field in study['fields'].values():
      cfg = FullPlumeCase.model_validate_json(json.dumps(field['input']), strict=True)
      assert canonical_digest(cfg) == field['input_digest_sha256']
      assert field['mixed_rings'] == cfg.march.rings == 32
      assert field['mixed_handoff_diameters'] == study['scale']
      assert field['minimum_outgoing_axial_mach'] > 1.001
      assert field['cell_error_bound'] <= 1.e-8
      assert [(v['nodes'], v['stations']) for v in field['mixing_checks']] == [(32, 161), (64, 641), (128, 1281)]
      assert all(q['flux_bound'] <= 1.e-8 for q in field['mixing_checks'])
      assert len(field['fields']) == 5
      sections = archive.decode_sections(field['sections'])
      assert field['caps'][-1] == field['core_span'][2]
      assert field['spans'][0][2] == len(sections)-1
      cells = field['cycles']
      assert len(cells) == field['complete_cells']
      assert [v[-1] for v in cells[-2:]] == [1, 2]
      assert cells[-1][1][0] == field['shock_end_m'] < field['fields'][2][0] < field['fields'][0][0]
      for j, (last, (start, values, peak, weak)) in enumerate(zip(field['caps'], cells, strict=True)):
        assert start == (cells[j-1][1][0] if j else 0.) < values[0]
        assert (weak > 0) == (peak <= .01)
        assert (field['caps'][j-1] if j else 0) < last < len(sections)
        assert isclose(sections[last, 0], values[5], rel_tol=1.e-6, abs_tol=1.e-10)
        assert isclose(sections[last, 1], values[6], rel_tol=1.e-6, abs_tol=1.e-10)
      ####
      for key in archive.TOTALS:
        i = pairs.COLUMNS.index(key)
        total = field['fields'][0][i]
        assert isclose(sum(v[i] for k, (_, v) in field['parts'].items() if k != 'layer'), total, rel_tol=2.e-7)
        assert isclose(sum(q[1][i] for q in cells)+field['parts']['layer'][1][i], total, rel_tol=2.e-7)
      ####
    ####
  ####
####


def test_binary_mesh_checks_cover_every_retained_field(atlas):
  ledger = json.loads((mixed.COVERAGE/'mixed_meshes_v1.json').read_bytes())
  page = pairs.OUTPUT.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  assert sha256(page).hexdigest() == ledger['data_sha256']
  fields = [c for case in atlas.values() for c in case['fields'].values()]
  assert ledger['launches'] == len(atlas) and ledger['fields'] == len(fields)
  assert ledger['withheld'] == 250-len(fields)
  assert ledger['files'] == 4*len(fields)
  assert ledger['cells'] == sum(f['complete_cells'] for f in fields)
  assert ledger['shared_faces'] == 2*(ledger['cells']-len(fields))
  assert ledger['meshes'] == 2*(6*len(fields)+ledger['cells'])
  assert ledger['triangles'] > ledger['components'] >= ledger['meshes']
  assert ledger['partition_error'] <= 1.e-8 and ledger['mirror_error'] <= 1.e-8
  assert ledger['inventory_error'] <= 3.e-7 and max(v['peak'] for v in ledger['volumes'].values()) <= .005
####


def test_roadmap_keeps_each_comparison_in_its_primary_group(atlas):
  with (mixed.COVERAGE/'matrix_v1.csv').open(encoding='utf-8') as stream:
    groups = {r['id']: r for r in csv.DictReader(stream)}
  ####
  with mixed.COMPARISON.open(encoding='utf-8') as stream:
    decisions = list(csv.DictReader(stream))
  ####
  page = pairs.OUTPUT.read_bytes().split(b'id="paired-data">')[1].split(b'</script>')[0]
  data = json.loads(page)
  assert len(set(r['guide_id'] for r in decisions)) == len(decisions) == 2382
  decisions = [r for r in decisions if float(r['gamma']) == 1.4 and float(r['reservoir_K']) == 800.]
  assert len(decisions) == 250
  assert sum(int(g['size_attempts']) for g in groups.values()) == 9732
  assert sum(int(g['size_endpoints']) for g in groups.values()) == 7826
  assert sum(int(g['mixed_attempts']) for g in groups.values()) == 2382
  for group in groups.values():
    assert int(group['mixed_attempts']) <= int(group['size_attempts'])
    assert int(group['mixed_from_bulk']) <= int(group['size_bulk'])
    assert int(group['mixed_outputs'])-int(group['mixed_from_bulk']) <= int(group['size_train'])
    assert int(group['mixed_outputs'])+int(group['mixed_withheld']) == int(group['mixed_attempts'])
  ####
  for row in decisions:
    assert row['production_allowed'] == 'no' and row['standard'] in ('train', 'bulk')
    group = groups[row['group']]
    assert row['shape'] == group['shape'] and row['nozzle'] == group['nozzle']
    name = row['guide_id']
    key = row['comparison'].split('#')[1].split('/0.1/')[0]
    speed = str(int(float(row['crosswind_mps'])))
    assert data['pairs'][key][speed]['guide_id'] == name
    assert data['pairs'][key][speed]['route'] == row['standard']
    tested = atlas[name.rsplit('-', 1)[0]]['fields'].get(speed)
    if tested is None:
      assert row['experimental'] != 'conditional' and not row['mixed_id']
      assert row['comparison'].endswith('/trials') and not row['mixed_ten_end_m']
      continue
    ####
    assert row['experimental'] == 'conditional' and row['comparison'].endswith('?pressure=mixed')
    assert data['mixed'][key]['fields'][speed] == tested
    assert int(row['mixed_complete_cells']) == tested['complete_cells']
    assert row['mixed_input_sha256'] == tested['input_digest_sha256']
    for prefix, field in (('standard', data['pairs'][key][speed]), ('mixed', tested)):
      for label, j in (('ten', 2), ('whole', 0)):
        for quantity in ('end_m', 'maximum_diameter_m', 'max_mach', 'volume_mean_temperature_K'):
          assert float(row[f'{prefix}_{label}_{quantity}']) == field['fields'][j][data['columns'].index(quantity)]
        ####
      ####
    ####
  ####
####
