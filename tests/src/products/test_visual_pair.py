"""A single user operating point compared with a matched still-air control."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume.models.plume.full_plume import solve_full_plume, still_air_control
from exhaust_plume.models.plume.full_source import FullPlumeCase, WindFrame
from exhaust_plume.products import _visual_full, visual_cli
from exhaust_plume.products._visual_full import export_full


FIXTURE = Path(__file__).resolve().parents[3]/'fixtures/products/visual_full_v1.json'


def _case(**kwargs):
  spec = json.loads(FIXTURE.read_bytes())
  spec['march']['rings'] = 16
  spec['verification_rings'] = []
  spec.update(kwargs)
  return FullPlumeCase.model_validate_json(json.dumps(spec))
####


@pytest.mark.parametrize(('air', 'nozzle', 'wind', 'options'), [
  ((0., 0., 0.), (-60., 10., -20.), (60., -10., 20.), []),
  ((-40., 0., 0.), (-20., 0., 0.), (-20., 0., 0.), []),
  ((-55., 30., 40.), (-30., 0., 0.), (-25., 30., 40.), ['--allow-turn']),
  ((5., 30., -40.), (5., 0., 0.), (0., 30., -40.), []),
])
def test_shared_velocities_replace_the_file_wind_and_keep_both_frames(tmp_path, capsys, air, nozzle, wind, options):
  case = _case(wind_mps=(5., 28., -10.))
  cfg, out = tmp_path/'motion.json', tmp_path/'pair'
  cfg.write_text(case.model_dump_json())
  args = ['--full', '--config', str(cfg), '--output-dir', str(out), '--compare-still', '--summary',
          '--no-preview', '--ring-segments', '8', '--nozzle-velocity', *map(str, nozzle), *options]
  if any(air):
    args.extend(['--air-velocity', *map(str, air)])
  ####
  assert visual_cli.main(args) == 0
  assert 'Air relative to nozzle' in capsys.readouterr().out
  still, moving = json.loads((out/'visual_pair.json').read_bytes())['members']
  assert still['config']['wind_mps'] == [0., 0., 0.] and 'wind_frame' not in still
  assert moving['config']['wind_mps'] == list(wind)
  assert moving['wind_frame'] == dict(air_mps=list(air), nozzle_mps=list(nozzle))
  assert ('counterflow' in moving) == (wind[0] < 0. and not options)
  assert ('oblique_turn' in moving) == bool(options)
  full = json.loads((out/'visual_full.json').read_bytes())
  assert full['wind_frame'] == moving['wind_frame'] and full['source_digest_sha256'] == moving['source_digest_sha256']
  assert full['audit']['momentum'] < 1.e-7
  if options:
    assert full['oblique_turn']['turn_reached']
  elif wind[0] < 0.:
    assert full['counterflow']['forward_only'] and full['plume_end_m'] is None
  else:
    assert full['plume_end_m'] is not None
  ####
####


@pytest.mark.parametrize(('air', 'angle', 'speed', 'relative'), [
  (20., 0., 30., (50., 0., 0.)),
  (20., 360., 30., (50., 0., 0.)),
  (20., 180., 30., (10., 0., 0.)),
  (30., 180., 30., (0., 0., 0.)),
  (80., 180., 30., (-50., 0., 0.)),
  (25., 90., 30., (30., 25., 0.)),
  (25., 270., 30., (30., -25., 0.)),
  (60., 120., 30., (0., 30.*np.sqrt(3.), 0.)),
  (60., 240., 30., (0., -30.*np.sqrt(3.), 0.)),
])
def test_wind_from_vehicle_heading_preserves_direct_and_transverse_limits(air, angle, speed, relative):
  frame = WindFrame.from_heading(air, angle, speed)
  assert frame.relative_mps == pytest.approx(relative)
  assert all(v == 0. for v, expected in zip(frame.relative_mps, relative, strict=True) if expected == 0.)
  assert np.linalg.norm(frame.air_mps) == pytest.approx(air)
  assert frame.nozzle_mps == (-speed, 0., 0.)
####


@pytest.mark.parametrize(('args', 'expected'), [
  (['--vehicle-speed', '30'], (30., 0., 0.)),
  (['--wind-from', '50', '0'], (50., 0., 0.)),
  (['--wind-from', '80', '180', '--vehicle-speed', '30'], (-50., 0., 0.)),
  (['--wind-from', '50', '270', '--nozzle-velocity', '10', '0', '30'], (-10., -50., -30.)),
  (['--air-velocity', '-30', '0', '0', '--vehicle-speed', '30'], (0., 0., 0.)),
])
def test_wind_from_cli_replaces_the_config_and_retains_both_vectors(tmp_path, args, expected):
  cfg, out = tmp_path/'source.json', tmp_path/'field'
  cfg.write_text(_case(wind_mps=[0., 40., 30.]).model_dump_json())
  assert visual_cli.main(['--full', '--config', str(cfg), '--output-dir', str(out), '--ring-segments', '8',
                          '--no-preview', *args]) == 0
  row = json.loads((out/'visual_full.json').read_bytes())
  assert tuple(row['config']['wind_mps']) == expected
  frame = WindFrame.model_validate_json(json.dumps(row['wind_frame']))
  assert frame.relative_mps == expected
  assert ('counterflow' in row) == (expected[0] < 0.)
  assert (row['plume_end_m'] is None) == (expected[0] < 0.)
####


def test_wind_from_rejects_ambiguous_or_invalid_headings(tmp_path):
  cfg, out = tmp_path/'source.json', tmp_path/'field'
  cfg.write_text(_case().model_dump_json())
  for flags in (['--vehicle-speed', '30'], ['--wind-from', '25', '90'], ['--full', '--wind-from', '-2', '90'],
                ['--full', '--wind-from', '50', '361'], ['--full', '--vehicle-speed', '-2'],
                ['--full', '--wind-from', '50', 'nan'], ['--full', '--vehicle-speed', 'inf'],
                ['--full', '--vehicle-speed', '10', '--nozzle-velocity', '0', '0', '0'],
                ['--full', '--air-velocity', '2', '3', '4', '--wind-from', '20', '180'],
                ['--full', '--wind-from', '20', '0', '--counterflow', '5']):
    with pytest.raises(SystemExit):
      visual_cli.main(['--config', str(cfg), '--output-dir', str(out), *flags])
    ####
  ####
  assert not out.exists() or not list(out.iterdir())
####


def test_velocity_frame_uses_relative_motion_and_rejects_ambiguous_commands(tmp_path):
  frame = WindFrame(air_mps=(-50., 30., 40.), nozzle_mps=(-25., 3., 2.))
  assert frame.relative_mps == WindFrame(air_mps=(-25., 27., 38.)).relative_mps
  with pytest.raises(ValueError):
    WindFrame(air_mps=(0., float('nan'), 0.))
  ####
  with pytest.raises(ValueError, match='finite'):
    WindFrame(air_mps=(1.e308, 0., 0.), nozzle_mps=(-1.e308, 0., 0.))
  ####
  cfg, out = tmp_path/'source.json', tmp_path/'assets'
  cfg.write_text(_case().model_dump_json())
  for flags in ([], ['--full', '--coflow', '5'], ['--full', '--crosswind', '0', '0'], ['--full', '--counterflow', '2'],
                ['--full', '--compare-still', '--nozzle-velocity', '2', '0', '0'], ['--full', '--allow-turn']):
    with pytest.raises(SystemExit):
      visual_cli.main(['--config', str(cfg), '--output-dir', str(out), '--air-velocity', '2', '0', '0', *flags])
    ####
  ####
  assert not out.exists() or not list(out.iterdir())
####


def test_pair_recomputes_still_air_using_one_pressure_solve(tmp_path, monkeypatch, capsys):
  cfg, out = tmp_path/'input.json', tmp_path/'pair'
  cfg.write_text(_case().model_dump_json())
  calls = []

  def solve(case):
    calls.append(case)
    return solve_full_plume(case)
  ####

  monkeypatch.setattr(_visual_full, 'solve_full_plume', solve)
  assert visual_cli.main([
    '--full', '--config', str(cfg), '--output-dir', str(out), '--compare-still', '--summary',
    '--coflow', '10', '--crosswind', '-15', '20', '--exit-diameter', '0.25', '--minimum-exhaust', '0.125',
    '--sample-xyz', '0', '0', '0', '--channel', 'mach', '--ring-segments', '12', '--split-regions',
  ]) == 0
  log = capsys.readouterr().out
  assert 'Still air' in log and 'Requested wind' in log
  assert len(calls) == 1 and calls[0].wind_mps == (10., -15., 20.)
  pair = json.loads((out/'visual_pair.json').read_bytes())
  still, moving = pair['members']
  assert [c['member'] for c in (still, moving)] == ['still', 'wind']
  assert still['exit'] == moving['exit'] and still['exit_diameter_m'] == pytest.approx(.25)
  assert still['config']['wind_mps'] == [0., 0., 0.] and not still['wind_coupled'] and moving['wind_coupled']
  assert still['source_digest_sha256'] != moving['source_digest_sha256']
  assert 0 < moving['plume_end_m'] < still['plume_end_m']
  assert moving['retained']['tip_center_m'][1] < 0 < moving['retained']['tip_center_m'][2]
  assert still['retained']['tip_center_m'][1:] == [0., 0.]
  assert 0 < moving['shock_end_m'] <= still['shock_end_m']
  assert [r['peak_departure'] for r in still['cells']] == [r['peak_departure'] for r in moving['cells']]
  reference = solve_full_plume(calls[0].with_conditions(coflow_mps=0., crosswind_mps=(0., 0.)))
  rows = list(csv.DictReader((out/'visual_pair.csv').read_text().splitlines()))
  for c, prefix in ((still, 'visual_still'), (moving, 'visual_full')):
    native = json.loads((out/f'{prefix}.json').read_bytes())
    assert native['sample']['status'] == 'inside' and native['mesh_channel'] == 'mach'
    assert native['source_digest_sha256'] == c['source_digest_sha256']
    assert all((out/name).is_file() for name in c['files'])
    for suffix in ('', '_cutaway', '_parts', '_parts_cutaway'):
      assert (out/f'{prefix}{suffix}.glb').read_bytes()[:4] == b'glTF'
    ####
    page = (out/f'{prefix}.html').read_text()
    assert f'href="{prefix}_parts.html"' in page and 'href="visual_pair.html"' in page
    assert any(r['part'] == 'minimum' and r['minimum'] == .125 for r in c['regions'])
    group = [row for row in rows if row['member'] == c['member']]
    assert len(group) == len(c['regions']) == len(native['inventory'])
    for row, part in zip(group, native['inventory'], strict=True):
      assert row['part'] == part['part'] and float(row['volume_m3']) == part['volume_m3']
      assert float(row['volume_mean_temperature_K']) == part['fields']['temperature_K'][1]
      for j, axis in enumerate('xyz'):
        assert float(row[f'span_{axis}_m']) == part['bounds_max_m'][j]-part['bounds_min_m'][j]
      ####
    ####
  ####
  with np.load(out/'visual_still.npz') as array:
    np.testing.assert_array_equal(array['arc_m'], reference.sections.arc_m)
    np.testing.assert_array_equal(array['radius_m'], reference.sections.radius_m)
  ####
  page = (out/'visual_pair.html').read_text()
  assert '/* PLUME_PAIR */' not in page and 'href="visual_still.html"' in page
  data = json.loads(page.split('id="pair" type="application/json">')[1].split('</script>')[0])
  assert data['members'] == pair['members']
  assert all(m['sample']['status'] == 'inside' for m in pair['members'])
  assert data['tables']['csv'] == (out/'visual_pair.csv').read_text()
  assert json.loads(data['tables']['json']) == pair
  assert data['plots'][0]['down'] == [0.]*len(reference.sections.arc_m)
  assert data['plots'][1]['down'][-1] == pytest.approx(moving['retained']['crosswind_drift_m'])
####


def test_pair_constraint_uses_a_straight_unconstrained_control():
  case = _case(ambient_pressure_Pa=101325., total_pressure_Pa=111457.5, wind_mps=[0., 50., 0.])
  wind = solve_full_plume(case.with_bend_limit(2.))
  still = still_air_control(wind)
  expected = solve_full_plume(case.with_conditions(crosswind_mps=(0., 0.)))
  assert wind.bend is not None and still.bend is None
  assert wind.core is still.core and still.case.mixing == case.mixing
  np.testing.assert_array_equal(still.sections.center_m, expected.sections.center_m)
  assert max(still.audit.maximum_error, wind.audit.maximum_error) < 1.e-8
####


@pytest.mark.parametrize('pressure,route', [(1., 'free'), (100., 'bulk')])
def test_open_window_or_bulk_adjustment_never_gets_a_decay_distance(tmp_path, pressure, route):
  case = _case(ambient_pressure_Pa=pressure, verification_rings=[64])
  cfg, out = tmp_path/'input.json', tmp_path/'output'
  cfg.write_text(case.model_dump_json())
  paths = export_full(cfg, out, preview=False, compare_still=True, segments=8)
  assert not any(p.suffix == '.html' for p in paths)
  a, b = json.loads((out/'visual_pair.json').read_bytes())['members']
  assert a['route'] == b['route'] == route
  assert all(c['shock_end_m'] is None and c['wave_count'] is None for c in (a, b))
  if route == 'free':
    assert a['retained'] == b['retained'] and not b['wind_coupled'] and b['plume_end_m'] is None
  else:
    assert b['wind_coupled'] and b['plume_end_m'] > 0
  ####
####


def test_pair_failure_cannot_publish_one_side(tmp_path, monkeypatch):
  cfg, out = tmp_path/'input.json', tmp_path/'output'
  cfg.write_text(_case(ambient_pressure_Pa=1.).model_dump_json())
  out.mkdir()
  marker = out/'visual_still.html'
  marker.write_text('keep')
  with pytest.raises(FileExistsError, match='visual_still'):
    export_full(cfg, out, compare_still=True, preview=False)
  ####
  assert marker.read_text() == 'keep'

  def fail(*args, **kwargs):
    raise ValueError('comparison failed')
  ####

  monkeypatch.setattr(_visual_full, 'write_pair', fail)
  with pytest.raises(ValueError, match='comparison failed'):
    export_full(cfg, out/'new', compare_still=True, preview=False, segments=8)
  ####
  assert not list((out/'new').iterdir())
  with pytest.raises(ValueError, match='nonzero wind'):
    export_full(cfg, out/'zero', compare_still=True, preview=False, crosswind_mps=(0., 0.))
  ####
  with pytest.raises(SystemExit):
    visual_cli.main(['--config', str(cfg), '--output-dir', str(out), '--compare-still'])
  ####
####


@pytest.mark.parametrize(('cells', 'steps', 'stop'), [(2, 75000, 'max-cell-limit'), (64, 20, 'step-limit')])
def test_a_larger_budget_replays_the_same_annuli_and_continues_to_decay(cells, steps, stop):
  case = _case()
  short = case.with_pressure_budget(cells, steps)
  partial = solve_full_plume(short)
  assert partial.stop == stop and partial.core.route == 'partial'
  assert partial.end_m is None and partial.shock_end_m is None
  assert partial.completed_cells == (2 if cells == 2 else 0)
  longer = short.with_pressure_budget(128, 150000)
  assert longer.march.pressure_tolerance == short.march.pressure_tolerance
  assert longer.march.persistence_cells == short.march.persistence_cells
  assert longer.march.max_axial_distance_m == short.march.max_axial_distance_m
  assert longer.with_pressure_budget(128, 150000) is longer
  flow = solve_full_plume(longer)
  assert flow.core.route == 'train' and flow.completed_cells > partial.completed_cells
  assert flow.end_m > flow.shock_end_m > 0 and flow.audit.maximum_error < 1.e-8
  assert flow.core.cells[-1].weak_count == case.march.persistence_cells
  assert flow.core.cells[:partial.completed_cells] == partial.core.cells
  for field, values in vars(partial.core.sections).items():
    np.testing.assert_array_equal(values, getattr(flow.core.sections, field)[:len(values)])
  ####
####


def test_comparison_exposes_the_terminating_numerical_guard(tmp_path, capsys):
  cfg, out = tmp_path/'input.json', tmp_path/'output'
  cfg.write_text(_case(verification_rings=[{'rings': 24, 'step_divisor': 2, 'budget_multiplier': 2}]).model_dump_json())
  base = ['--full', '--config', str(cfg), '--output-dir', str(out), '--compare-still', '--pressure-budget']
  assert visual_cli.main([*base, '2', '4000', '--ring-segments', '8', '--summary']) == 0
  summary = capsys.readouterr().out
  assert summary.count('Numerical stops') == 2 and summary.count('Pressure decay unconfirmed') == 2
  for member in json.loads((out/'visual_pair.json').read_bytes())['members']:
    assert member['plume_end_m'] is None and member['shock_end_m'] is None and member['wave_count'] == 2
    assert member['route'] == 'partial' and member['stop'] == 'max-cell-limit'
    assert [g['stop'] for g in member['pressure_stops']] == ['max-cell-limit']*2
    case = FullPlumeCase.model_validate_json(json.dumps(member['config']))
    assert case.march.max_cells == 2 and case.march.max_steps == 4000
    assert case.verification_rings[0].settings(case.march).max_steps == 8000
  ####
  with pytest.raises(ValueError):
    _case().with_pressure_budget(0, 10000)
  ####
  with pytest.raises(ValueError):
    _case().with_pressure_budget(4, 0)
  ####
####


def test_pair_where_uses_the_native_selected_shells_not_a_solid_disk(tmp_path):
  cfg, out = tmp_path/'input.json', tmp_path/'output'
  cfg.write_text(_case().model_dump_json())
  assert visual_cli.main([
    '--full', '--config', str(cfg), '--output-dir', str(out), '--compare-still', '--ring-segments', '8',
    '--where', 'exhaust_fraction', 'ge', '.1', '--where', 'exhaust_fraction', 'lt', '.5', '--selection-glb',
    '--sample-sr', '0', '0',
  ]) == 0
  html = (out/'visual_pair.html').read_text()
  payload = json.loads(html.split('id="pair" type="application/json">')[1].split('</script>')[0])
  rows = [r for r in csv.DictReader((out/'visual_pair.csv').read_text().splitlines()) if r['part'] == 'selection']
  assert len(rows) == 2
  for member, asset, row, prefix in zip(payload['members'], payload['plots'], rows, ('visual_still', 'visual_full'), strict=True):
    original = json.loads((out/f'{prefix}_selection.json').read_bytes())
    summary = member['gas_selection']['summary']
    assert member['sample']['zone']['arc_m'] == 0
    assert float(row['volume_m3']) == summary['volume_m3'] == original['summary']['volume_m3']
    assert float(row['occupied_path_m']) == summary['occupied_path_m']
    assert json.loads(row['where_json']) == original['conditions']
    assert int(row['components']) == len(original['components']) > 0
    assert f'href="{prefix}_selection.html"' in (out/f'{prefix}.html').read_text()
    selection = (out/f'{prefix}_selection.html').read_text()
    assert f"pockets?'{prefix}_selection'" in selection
    assert any(p[1] > 0 for strip in asset['selection'] for p in strip)
    actual = sorted((a[0], a[1], b[1], a[2], b[2]) for strip in asset['selection'] for a, b in zip(strip, strip[1:]))
    expected = sorted((h, lo, hi, outer, tip) for h, _, _, _, lo, hi, outer, tip in original['geometry']['annuli'])
    assert actual == expected
  ####
####
