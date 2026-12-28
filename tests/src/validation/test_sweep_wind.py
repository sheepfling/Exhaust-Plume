"""Check the input-specific wind sweep separately from the fixed bearing study."""

import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts import coverage_wind_models as models, sweep_plume_wind as sweep

FIXTURE = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'


def _rows(table):
  return list(csv.DictReader(StringIO(table)))
####


def _data(result):
  assert set(sweep.OUTPUTS) == set(result)
  spec = json.loads(result['sweep.json'])
  data = json.loads(result['wind_angles.html'].split('id="payload">')[1].split('</script>')[0])
  assert not data['production_claim_allowed'] and not spec['production_claim_allowed']
  assert data['protocol_sha256'] == sha256(result['sweep.json'].encode()).hexdigest()
  assert set(data['sha256']) == {f for f in sweep.OUTPUTS if f.endswith('.csv')}
  for file, digest in data['sha256'].items():
    assert digest == sha256(result[file].encode()).hexdigest()
  ####
  return data, spec
####


def _check_meshes(result, tmp_path, *, windows, cells):
  node = shutil.which('node')
  if node:
    page = tmp_path/'wind_angles.html'
    page.write_text(result['wind_angles.html'], encoding='utf-8')
    script = FIXTURE.parents[2]/'scripts/check_counterflow_meshes.cjs'
    report = json.loads(subprocess.check_output([node, str(script), '--sweep', str(page)]))
    refs = report.get('windows', {})
    assert refs.get('meshed', 0) == windows and refs.get('cells', 0) == cells
    assert report['files'] == 4*report['fields']+2*windows
    assert max(v['peak'] for v in report['volumes'].values()) <= .005
  ####
####


def test_still_pressure_is_solved_once_for_both_signs_and_a_turn(monkeypatch, tmp_path):
  calls = []
  solve = sweep.solve_full_plume

  def record(case):
    calls.append(case)
    return solve(case)
  ####

  monkeypatch.setattr(sweep, 'solve_full_plume', record)
  cfg = sweep.FullPlumeCase.model_validate_json(FIXTURE.read_bytes()).with_pressure_decay(persistence_cells=3)
  file = tmp_path/'longer.json'
  file.write_text(cfg.model_dump_json(), encoding='utf-8')
  result = sweep.build([file], [20], [40], 30, [16, 24])
  data, spec = _data(result)
  assert len(calls) == 1 and calls[0].wind_speed == 0.
  control = spec['cases'][0]
  assert control['control_sha256'] == sweep.canonical_digest(calls[0])
  assert control['source_sha256'] == sha256(file.read_bytes()).hexdigest()
  assert control['control']['profile']['nodes'] == 128
  assert control['control']['verification_rings'] == [24]
  fields = sweep.angles._decode(data['cases'][control['setting']]['series']['20/40'])
  assert len(fields) == 7 and [item['angle'] for item in fields if 'turn' in item] == [150]
  assert fields[4]['forward']['case']['axial_mps'] == 0.
  assert fields[6]['forward']['case']['axial_mps'] == -20.
  assert fields[6]['forward']['case']['final_length_m'] is None
  _check_meshes(result, tmp_path, windows=0, cells=0)
  for name, content in result.items():
    (tmp_path/name).write_text(content, encoding='utf-8')
  ####
  page = models.build([tmp_path])
  payload = json.loads(page.split('id="models">')[1].split('</script>')[0])
  study, = payload['studies']
  group, = study['groups']
  three, = group['series']
  assert payload['production_claim_allowed'] is False and study['fixed'] is False
  assert study['sha256'] == sha256(result['wind_angles.html'].encode()).hexdigest()
  assert three == dict(vehicle=20, wind=40, fields=[fields[i]['forward'] for i in [0, 3, 6]])
  assert len(calls) == 1
  with pytest.raises(ValueError, match='Duplicate wind study'):
    models.build([tmp_path, tmp_path])
  ####
  with pytest.raises(ValueError, match='Wrong or incomplete field'):
    models._select(sweep.angles._encode(fields), control['setting'], 30, 30, 40)
  ####
  with pytest.raises(ValueError, match='Incomplete direction sweep'):
    models._select(sweep.angles._encode(fields[:-1]), control['setting'], 30, 20, 40)
  ####
  rows = _rows(result['cases.csv'])
  assert len(rows) == 8
  assert all(r['pressure'] == 'train' and r['parent_sha256'] == control['control_sha256'] for r in rows)
  faces = _rows(result['handoffs.csv'])
  parts = _rows(result['regions.csv'])
  trials = _rows(result['pressure.csv'])
  assert len(faces) and [int(f['weak_count']) for f in faces if f['from_deg'] == '0'][-3:] == [1, 2, 3]
  assert len(faces) == sum(int(r['retained_cells'] or 0) for r in rows)
  assert len(faces) == len([p for p in parts if p['part'] == 'cell'])
  assert len(trials) == sum(int(r['pressure_trials'] or 0) for r in rows)
  assert {r['pressure_trials'] for r in rows if r['retained_m']} == {'2'}
  for r in rows:
    areas = [p for p in parts if p['input_sha256'] == r['input_sha256']]
    assert any(p['part'] == 'retained' for p in areas) == bool(r['retained_m'])
  ####
####


def test_equal_speeds_empty_pressure_ledgers_and_replay(tmp_path, capsys):
  raw = json.loads(FIXTURE.read_text(encoding='utf-8'))
  src = sweep.wind.discharge(sweep.FullPlumeCase.model_validate_json(FIXTURE.read_bytes()))
  raw.update(ambient_pressure_Pa=src.pressure_Pa, case_id='still </script> /* WIND_PARTS */')
  file = tmp_path/'matched.json'
  file.write_text(json.dumps(raw), encoding='utf-8')
  output = tmp_path/'study'
  args = ['--config', str(file), '--wind-speed', '30.5', '--vehicle-speed', '30.5',
          '--step-deg', '90', '--pressure-grids', '16', '--output-dir', str(output)]
  sweep.main(args)
  result = {name: (output/name).read_text(encoding='utf-8') for name in sweep.OUTPUTS}
  data, _ = _data(result)
  assert data['vehicles'] == data['speeds'] == [30.5]
  assert 'still </script>' not in result['wind_angles.html']
  assert not _rows(result['handoffs.csv']) and not _rows(result['pressure.csv'])
  rows = _rows(result['cases.csv'])
  assert len(rows) == 3 and {r['retained_cells'] for r in rows} == {'0'}
  assert float(rows[-1]['axial_mps']) == float(rows[-1]['crosswind_mps']) == 0.
  assert float(rows[-1]['final_length_m']) > 0.
  sweep.main([*args, '--check'])
  html = tmp_path/'three.html'
  options = ['--sweep', str(output), '--output', str(html)]
  models.main(options)
  models.main([*options, '--check'])
  assert 'still </script>' not in html.read_text(encoding='utf-8')
  with pytest.raises(SystemExit):
    models.main([*options[:-1], str(output/'wind_angles.html')])
  ####
  html.write_bytes(b'obsolete')
  with pytest.raises(SystemExit):
    models.main([*options, '--check'])
  ####
  assert html.read_bytes() == b'obsolete'
  stale = output/'handoffs.csv'
  stale.write_text('changed', encoding='utf-8')
  with pytest.raises(ValueError, match='do not match'):
    models.build([output])
  ####
  with pytest.raises(SystemExit):
    sweep.main([*args, '--check'])
  ####
  assert 'Changed output handoffs.csv' in capsys.readouterr().err
  assert stale.read_bytes() == b'changed'
####


@pytest.mark.parametrize('values', [[], [-1], [0, 0], [float('nan')], [float('inf')]])
def test_invalid_speeds_are_rejected_before_solving(values):
  with pytest.raises(ValueError, match='speeds'):
    sweep.build([FIXTURE], [0], values, 15)
  ####
####


def test_uncoupled_windows_are_measured_once_per_atmosphere_and_nozzle(tmp_path):
  result = sweep.build([FIXTURE], [0, 30], [50, 100], 15, [16],
                       nozzles=[('round', '9', '0'), ('cone', '4', '7.5')],
                       heights=[80.], pressures=[0.], diameters=[.1, .2])
  data, spec = _data(result)
  assert len(data['order']) == len(data['summaries']) == len(spec['cases']) == 8
  assert not _rows(result['cases.csv']) and not _rows(result['pressure.csv']) and not _rows(result['handoffs.csv'])
  _check_meshes(result, tmp_path, windows=8, cells=0)
  for name, content in result.items():
    (tmp_path/name).write_text(content, encoding='utf-8')
  ####
  groups = models._study(tmp_path)['groups']
  assert len(groups) == 8 and all(not g['series'] for g in groups)
  assert all(g['reference'] == data['cases'][g['setting']]['reference'] for g in groups)
  settings = _rows(result['settings.csv'])
  regions = _rows(result['regions.csv'])
  assert {row['pressure'] for row in settings} == {'free'}
  assert {row['pressure_stop'] for row in settings} == {'vacuum', 'ambient-knudsen-limit'}
  assert {r['path'] for r in regions} == {'reference'}
  assert len([r for r in regions if r['part'] == 'retained']) == 8
  assert {r['wind_mps'] for r in regions} == {''}
  for i, (row, cfg) in enumerate(zip(settings, spec['cases'], strict=True)):
    key = cfg['setting']
    field = data['cases'][key]
    ref = field['reference']
    assert field['source']['nozzle'] == ('round' if i < 4 else 'cone')
    assert field['source']['exit_diameter_m'] == pytest.approx(.1 if i % 4 < 2 else .2)
    assert field['source']['ambient_Pa'] == (0. if i % 2 else pytest.approx(.8862795))
    assert cfg['altitude_km'] == (None if i % 2 else 80.)
    assert cfg['control_sha256'] == ref['input_sha256'] == row['control_sha256']
    assert not field['series'] and not ref['wind_coupled'] and row['sampled'] == '0'
    assert ref['shock_end_m'] is ref['final_length_m'] is ref['reference_cells'] is None
    assert float(row['window_length_m']) == ref['parts'][0]['end_m'] > 0.
    assert float(row['window_width_m']) == ref['parts'][0]['maximum_diameter_m'] > 0.
    assert ref['parts'][1]['volume_m3'] == ref['parts'][0]['volume_m3']
    assert ref['sections'][0] > 1
  ####
####


def test_short_march_saves_handoffs_without_claiming_decay_or_wind(tmp_path):
  short = sweep.FullPlumeCase.model_validate_json(FIXTURE.read_bytes()).with_pressure_budget(1, 1500)
  file = tmp_path/'short.json'
  file.write_text(short.model_dump_json(), encoding='utf-8')
  result = sweep.build([file], [0], [20], 90, [16])
  data, spec = _data(result)
  key = data['order'][0]
  ref = data['cases'][key]['reference']
  assert not _rows(result['cases.csv']) and ref['route'] == 'partial' and ref['reference_cells'] == 1
  assert ref['final_length_m'] is ref['shock_end_m'] is None
  assert ref['pressure_trials'][0]['stop'] == ref['pressure_stop'] == 'max-cell-limit'
  _check_meshes(result, tmp_path, windows=1, cells=1)
  face, = _rows(result['handoffs.csv'])
  assert face['path'] == 'reference' and face['input_sha256'] == spec['cases'][0]['control_sha256']
  assert float(face['end_m']) == ref['cycles'][0]['values']['end_m']
  assert float(face['momentum_error_bound']) <= 1.e-7
  assert any(p['part'] == 'cell' and p['cell'] == 1 for p in ref['parts'])
####


def test_reject_incomplete_bearing_sweep_or_invalid_dimensions(tmp_path):
  with pytest.raises(ValueError, match='divide 90'):
    sweep.build([FIXTURE], [0], [20], 7)
  ####
  with pytest.raises(ValueError, match='distinct'):
    sweep.build([FIXTURE], [0], [20], 15, pressures=[0., 0.])
  ####
  with pytest.raises(ValueError, match='repeat a nozzle'):
    sweep.build([FIXTURE], [0], [20], 15, nozzles=[('round', '9', '0')]*2)
  ####
  marker = tmp_path/'sweep.json'
  marker.write_bytes(b'previous run')
  with pytest.raises(SystemExit):
    sweep.main(['--config', str(FIXTURE), '--wind-speed', '5', '--exit-diameter', '0', '--output-dir', str(tmp_path)])
  ####
  assert marker.read_bytes() == b'previous run'
####


def test_guide_winds_report_vehicle_overtaking_and_a_separate_vacuum_window(tmp_path, monkeypatch):
  monkeypatch.setenv('PLUME_STUDY_WORKERS', '1')
  key = 'round-4-0/pa-101325'
  vacuum = 'round-9-0/vacuum'
  sweep.main(['--guide', 'standard', '--setting', key, '--setting', vacuum, '--vehicle-speed', '30',
              '--wind-speed', '20', '30', '80', '--output-dir', str(tmp_path)])
  data, plan, _ = models._source(tmp_path)
  assert plan['guide'] == data['guide'] == 'standard'
  assert data['order'] == [key, vacuum]
  assert data['cases'][vacuum]['reference']['wind_coupled'] is False
  assert data['cases'][vacuum]['reference']['final_length_m'] is None
  assert data['cases'][vacuum]['series'] == {}
  assert data['summaries'][1]['window_stop'] == 'density-window'
  assert data['summaries'][1]['sampled'] == 0
  table = tmp_path/sweep.CARDINALS
  rows = _rows(table.read_text(encoding='utf-8'))
  assert len(rows) == 9 and {r['setting'] for r in rows} == {key}
  assert {r['inlet'] for r in rows} == {'standard'}
  assert {r['pressure'] for r in rows} == {'bulk'}
  assert not any(r['retained_cells'] or r['shock_end_m'] or r['pressure_trials'] for r in rows)
  rear = [r for r in rows if r['direction'] == 'behind']
  assert [float(r['axial_mps']) for r in rear] == [10., 0., -50.]
  assert rear[1]['input_sha256'] == plan['cases'][0]['control_sha256']
  assert rear[0]['final_length_m'] and rear[1]['final_length_m'] and not rear[2]['final_length_m']
  assert rear[2]['ten_open'] == 'True' and not rear[2]['ten_length_m']
  assert float(rear[2]['ten_measured_m']) > 0.
  regions = _rows((tmp_path/'regions.csv').read_text(encoding='utf-8'))
  assert {p['path'] for p in regions if p['setting'] == vacuum} == {'reference'}
  for row in rows:
    part, = [r for r in regions if r['input_sha256'] == row['input_sha256'] and r['at_least'] == '0.1'
             and r['part'] == 'minimum']
    for item in ('max_x_m', 'min_y_m', 'max_z_m', 'volume_mean_temperature_K', 'volume_mean_pressure_Pa',
                 'volume_mean_mach', 'volume_m3', 'gas_mass_kg', 'exhaust_mass_kg'):
      assert row['ten_'+item] == part[item] and part[item] != ''
    ####
  ####
  assert models._study(tmp_path)['guide'] == 'standard'
  table.write_bytes(table.read_bytes()+b'wrong')
  with pytest.raises(ValueError, match='do not match'):
    models._source(tmp_path)
  ####
####


def test_guide_combined_retains_the_pressure_bracket_on_a_cut(monkeypatch):
  monkeypatch.setenv('PLUME_STUDY_WORKERS', '1')
  out = sweep.build_guide('combined', [30], [80], settings=['round-4-0/pa-101325'])
  rows = _rows(out[sweep.CARDINALS])
  assert [r['direction'] for r in rows] == ['ahead', 'across', 'behind']
  assert {r['inlet'] for r in rows} == {'mixed'}
  assert {r['retained_cells'] for r in rows} == {'16'}
  assert all(r['pressure_trials'] == '10' and r['censored_pressure_trials'] == '0' for r in rows)
  selected = rows[-1]
  assert selected['ten_open'] == 'True' and not selected['ten_length_m'] and not selected['final_length_m']
  assert float(selected['decay_earliest_m']) < float(selected['shock_end_m']) < float(selected['decay_latest_m'])
  assert float(selected['decay_latest_m']) < float(selected['retained_m'])
  assert (selected['decay_fewest_cells'], selected['decay_most_cells']) == ('14', '18')
  assert len(_rows(out['handoffs.csv'])) == 48
  assert len(_rows(out['pressure.csv'])) == 30
  for name in ('regions.csv', 'pressure.csv', 'cases.csv', 'handoffs.csv'):
    assert {r['inlet'] for r in _rows(out[name])} == {'mixed'}
  ####
  trials = [r for r in _rows(out['pressure.csv']) if r['from_deg'] == '180']
  assert len({r['trial'] for r in trials}) == 10
  assert len(json.loads(out['sweep.json'])['cases'][0]['pressure_trials_sha256']) == 64
####


def test_guide_rejects_overrides_unknown_atmospheres_and_duplicate_settings(tmp_path, monkeypatch):
  args = ['--wind-speed', '5', '--output-dir', str(tmp_path)]
  for values in (['--guide', 'standard', '--pressure-grids', '8'],
                 ['--guide', 'combined', '--nozzle', 'round', '4', '0'],
                 ['--config', str(FIXTURE), '--setting', 'round-9-0/vacuum'],
                 ['--guide', 'standard', '--setting', 'round-9-0/under', '--setting', 'round-9-0/under']):
    with pytest.raises(SystemExit):
      sweep.main(args+values)
    ####
  ####
  assert not list(tmp_path.iterdir())
  monkeypatch.setattr(sweep.wind.air, 'read_study', lambda: {})
  with pytest.raises(ValueError, match='Unknown guide setting'):
    sweep.build_guide('standard', [30], [80], settings=['round-4-0/missing'])
  ####
  with pytest.raises(ValueError, match='divide 90'):
    sweep.build_guide('combined', [30], [80], 8)
  ####
####
