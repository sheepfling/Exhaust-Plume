from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import sys

import pytest

from exhaust_plume.contracts import AxisymmetricZoneFieldResult, canonical_digest
from exhaust_plume.products import _visual_regions, _visual_washed, region_partition, signature_cli, visual_cli
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products.signature_cli import main as signature_main
from exhaust_plume.products.visual_cli import main as visual_main
from exhaust_plume.products.washed_regions import WashedCase, load_washed_partition
from exhaust_plume.providers import ShockCellVisualConfiguration
from exhaust_plume.validation.cli import main as validity_main

ROOT = Path(__file__).resolve().parents[3]
REGION_CONFIG = ROOT / 'fixtures/products/visual_regions_v1.json'
WASHED_CONFIG = ROOT / 'fixtures/products/visual_washed_v1.json'


@pytest.mark.parametrize('option,value', [
  ('--maximum-section-count', '0'), ('--ring-segments', '2'), ('--time-s', 'nan'),
])
def test_visual_cli_rejects_invalid_sampling_before_loading_config(tmp_path, option, value) -> None:
  output = tmp_path / 'output'
  with pytest.raises(SystemExit) as error:
    visual_main(['--config', str(tmp_path / 'missing.json'), '--output-dir', str(output), option, value])
  ####
  assert error.value.code == 2
  assert not output.exists()
####


@pytest.mark.parametrize('time', ['nan', 'inf', '-inf', '1e999'])
def test_signature_cli_rejects_nonfinite_time_before_loading_assets(tmp_path, time) -> None:
  output = tmp_path / 'output'
  with pytest.raises(SystemExit) as error:
    signature_main([
      '--asset', str(tmp_path / 'missing-asset.json'),
      '--request', str(tmp_path / 'missing-request.json'),
      '--output-dir', str(output), f'--time-s={time}',
    ])
  ####
  assert error.value.code == 2
  assert not output.exists()
####


def test_staging_checks_all_destinations_before_replacing_files(tmp_path: Path) -> None:
  output = tmp_path / 'output'
  output.mkdir()
  (output / 'a.json').write_text('previous')
  (output / 'z.json').mkdir()
  with pytest.raises(IsADirectoryError):
    with stage_exports(output) as staging:
      (staging / 'a.json').write_text('new')
      (staging / 'z.json').write_text('new')
    ####
  ####
  assert (output / 'a.json').read_text() == 'previous'
  assert sorted(path.name for path in output.iterdir()) == ['a.json', 'z.json']
####


def test_staging_rolls_back_failed_publication(tmp_path: Path, monkeypatch) -> None:
  output = tmp_path / 'output'
  output.mkdir()
  (output / 'a.json').write_text('previous')
  original_replace = Path.replace

  def replace(path, target):
    if path.name == 'c.json':
      raise OSError('publication failed')
    ####
    return original_replace(path, target)
  ####
  monkeypatch.setattr(Path, 'replace', replace)
  with pytest.raises(OSError, match='publication failed'):
    with stage_exports(output) as staging:
      for name in ('a.json', 'b.json', 'c.json'):
        (staging / name).write_text('new')
      ####
    ####
  ####
  assert sorted(path.name for path in output.iterdir()) == ['a.json']
  assert (output / 'a.json').read_text() == 'previous'
####


def test_staging_retains_backups_if_rollback_fails(tmp_path: Path, monkeypatch) -> None:
  output = tmp_path / 'output'
  output.mkdir()
  (output / 'a.json').write_text('previous')
  original_replace = Path.replace

  def replace(path, target):
    if path.name == 'z.json' or path.parent.name.startswith('.plume-backup-'):
      raise OSError('filesystem unavailable')
    ####
    return original_replace(path, target)
  ####
  monkeypatch.setattr(Path, 'replace', replace)
  with pytest.raises(OSError, match='backups retained'):
    with stage_exports(output) as staging:
      (staging / 'a.json').write_text('new')
      (staging / 'z.json').write_text('new')
    ####
  ####
  backups = list(output.glob('.plume-backup-*'))
  assert len(backups) == 1
  assert (backups[0] / 'a.json').read_text() == 'previous'
####


def test_staging_rolls_back_interrupted_publication(tmp_path: Path, monkeypatch) -> None:
  output = tmp_path / 'output'
  output.mkdir()
  (output / 'a.json').write_text('previous')
  original_replace = Path.replace

  def replace(path, target):
    if path.name == 'z.json':
      raise KeyboardInterrupt
    ####
    return original_replace(path, target)
  ####

  monkeypatch.setattr(Path, 'replace', replace)
  with pytest.raises(KeyboardInterrupt):
    with stage_exports(output) as staging:
      (staging / 'a.json').write_text('new')
      (staging / 'z.json').write_text('new')
    ####
  ####
  assert sorted(path.name for path in output.iterdir()) == ['a.json']
  assert (output / 'a.json').read_text() == 'previous'
####


@pytest.mark.parametrize('workflow', ['visual', 'signature'])
def test_cli_export_failure_preserves_existing_outputs(tmp_path: Path, monkeypatch, workflow: str) -> None:
  output = tmp_path / 'output'
  output.mkdir()
  existing = output / f'{workflow}_result.json'
  existing.write_text('previous result', encoding='utf-8')

  def fail(*args, **kwargs):
    raise RuntimeError('export failed')
  ####

  if workflow == 'visual':
    monkeypatch.setattr(visual_cli, 'render_visual_preview', fail)
    arguments = ['--config', str(ROOT / 'fixtures/products/visual_asset_v1.json')]
    command = visual_main
  else:
    monkeypatch.setattr(signature_cli, 'render_signature_plots', fail)
    arguments = ['--asset', str(ROOT / 'fixtures/products/signature_asset_v1.json'),
                 '--request', str(ROOT / 'fixtures/products/signature_request_v1.json')]
    command = signature_main
  ####
  with pytest.raises(RuntimeError, match='export failed'):
    command([*arguments, '--output-dir', str(output)])
  ####
  assert list(output.iterdir()) == [existing]
  assert existing.read_text(encoding='utf-8') == 'previous result'
####


def test_visual_cli_writes_file_driven_outputs(tmp_path: Path) -> None:
  output_dir = tmp_path / 'visual'
  assert visual_main([
    '--config', str(ROOT / 'fixtures/products/visual_asset_v1.json'),
    '--output-dir', str(output_dir),
    '--channel', 'core_radius_fraction',
    '--no-preview',
  ]) == 0
  assert (output_dir / 'visual_result.json').is_file()
  assert (output_dir / 'visual_mesh.json').is_file()
  assert (output_dir / 'visual_mesh.obj').is_file()
####


def test_visual_regions_preserves_nozzle_and_solver_data_without_matplotlib(tmp_path, capsys, monkeypatch) -> None:
  monkeypatch.setitem(sys.modules, 'matplotlib', None)
  output = tmp_path / 'regions'
  assert visual_main(['--regions', '--config', str(REGION_CONFIG), '--output-dir', str(output)]) == 0
  captured = capsys.readouterr()
  assert 'regions overlap and do not form a partition' in captured.err
  assert {p.name for p in output.iterdir()} == {
    'visual_regions.json', 'visual_regions.csv', 'visual_regions_case.json', 'visual_regions.html',
  }
  result = AxisymmetricZoneFieldResult.model_validate_json((output / 'visual_regions.json').read_bytes())
  record = json.loads((output / 'visual_regions_case.json').read_bytes())
  assert record['case'] == json.loads(REGION_CONFIG.read_bytes())
  assert record['assessment']['case_id'] == 'T2-A2-G2-under'
  assert record['assessment']['regime'] == 'underexpanded'
  assert record['assessment']['termination_reason'] == 'max-cell-limit'
  assert record['assessment']['zone_count'] == len(result.zones) == 6
  assert record['overlapping_zone_pairs'] == [['cell-1-zone-5', 'cell-1-zone-7']]
  assert record['result_digest_sha256'] == canonical_digest(result)
  assert record['snapshot_id'] == result.metadata.snapshot.snapshot_id
  assert record['result_id'] == result.metadata.result_id
  assert result.metadata.applicability.status.value == 'marginal'
  assert result.metadata.output_frame_id == 'straight-axisymmetric-xr'
  assert result.metadata.snapshot.time_s == 0.0

  with (output / 'visual_regions.csv').open(encoding='utf-8', newline='') as stream:
    for row, zone in zip(csv.DictReader(stream), result.zones, strict=True):
      assert row['zone_field_digest_sha256'] == record['zone_field_digest_sha256']
      assert row['zone_id'] == zone.zone_id
      assert row['region_type'] == zone.region_type
      assert row['region_label'] == zone.region_label
      assert json.loads(row['polygon_xr_m_json']) == zone.model_dump(mode='json')['polygon_xr_m']
      for key in ('static_pressure_Pa', 'static_temperature_K', 'density_kgpm3', 'mach', 'turn_angle_rad', 'shock_angle_rad'):
        assert (float(row[key]) if row[key] else None) == getattr(zone, key)
      ####
    ####
  ####
  html = (output / 'visual_regions.html').read_text(encoding='utf-8')
  header = html.split('<div id="controls"', 1)[0]
  assert 'id="zone-overlap"' in header
  assert 'Values in shared areas are ambiguous' in header
  assert '<code>cell-1-zone-5</code> and <code>cell-1-zone-7</code>' in header
  payload, _ = json.JSONDecoder().raw_decode(html.split('const DATA=', 1)[1])
  assert payload['overlapping_zone_pairs'] == record['overlapping_zone_pairs']
  assert payload['source']['result_id'] == result.metadata.result_id
  assert payload['zone_field_digest_sha256'] == record['zone_field_digest_sha256']
  assert payload['zones'] == result.model_dump(mode='json')['zones']
  assert not payload['interpolation_performed'] and not payload['revolution_performed']
####


def test_visual_regions_omits_overlap_warning_for_disjoint_interiors(tmp_path, capsys) -> None:
  case = json.loads(REGION_CONFIG.read_bytes())
  case.update(case_id='T2-A2-G1-P2', total_temperature_K=500.0, ambient_pressure_Pa=10000.0)
  case['gas']['gamma'] = 1.2
  config = tmp_path / 'disjoint.json'
  config.write_text(json.dumps(case), encoding='utf-8')
  output = tmp_path / 'regions'
  assert visual_main(['--regions', '--config', str(config), '--output-dir', str(output)]) == 0
  record = json.loads((output / 'visual_regions_case.json').read_bytes())
  assert record['overlapping_zone_pairs'] == []
  assert 'regions overlap' not in capsys.readouterr().err
  html = (output / 'visual_regions.html').read_text(encoding='utf-8')
  assert 'id="zone-overlap"' not in html
  assert 'Values in shared areas are ambiguous' not in html
####


def test_visual_regions_applies_nondefault_case_and_no_preview(tmp_path) -> None:
  case = json.loads(REGION_CONFIG.read_bytes())
  case.update(case_id='over', ambient_pressure_Pa=20402.793547568814, expansion_characteristics=4,
              compression_characteristics=2, pressure_match_rtol=1e-5)
  config = tmp_path / 'over.json'
  config.write_text(json.dumps(case), encoding='utf-8')
  output = tmp_path / 'regions'
  assert visual_main(['--regions', '--config', str(config), '--output-dir', str(output),
                      '--no-preview', '--time-s', '3.25']) == 0
  assert not (output / 'visual_regions.html').exists()
  result = AxisymmetricZoneFieldResult.model_validate_json((output / 'visual_regions.json').read_bytes())
  assert result.metadata.snapshot.time_s == 3.25
  assert result.metadata.provenance.configuration_digest_sha256 == canonical_digest(
    ShockCellVisualConfiguration(num_expansion_lines=4, num_compression_lines=2, pressure_match_rtol=1e-5)
  )
  assessment = json.loads((output / 'visual_regions_case.json').read_bytes())['assessment']
  assert assessment['regime'] == 'overexpanded'
  assert assessment['zone_count'] == len(result.zones) == 13
####


@pytest.mark.parametrize('change,reason', [
  ({'ambient_pressure_Pa': 17342.37451543349}, 'no-pressure-mismatch'),
  ({'max_cells': 0}, 'max-cell-limit'),
  ({'ambient_pressure_Pa': 100000.0}, 'numerical_failure'),
  ({'ambient_pressure_Pa': 0.01}, 'outside'),
  ({'unknown': True}, 'Extra inputs'),
])
def test_visual_regions_rejects_unavailable_cases_without_tube_fallback(tmp_path, capsys, change, reason) -> None:
  config = tmp_path / 'invalid.json'
  config.write_text(json.dumps(json.loads(REGION_CONFIG.read_bytes()) | change), encoding='utf-8')
  output = tmp_path / 'regions'
  with pytest.raises(SystemExit) as error:
    visual_main(['--regions', '--config', str(config), '--output-dir', str(output)])
  ####
  assert error.value.code != 0
  assert reason in capsys.readouterr().err
  assert not output.exists()
####


@pytest.mark.parametrize('option,value', [('--channel', 'mach'), ('--ring-segments', '24'), ('--maximum-section-count', '16')])
def test_visual_regions_rejects_tube_options(tmp_path, option, value) -> None:
  with pytest.raises(SystemExit) as error:
    visual_main(['--regions', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path), option, value])
  ####
  assert error.value.code == 2
  assert not list(tmp_path.iterdir())
####


def test_visual_regions_preserves_prior_files_and_stages_preview(tmp_path, monkeypatch) -> None:
  args = ['--regions', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path)]
  previous = tmp_path / 'visual_regions.html'
  previous.write_text('previous', encoding='utf-8')
  with pytest.raises(SystemExit):
    visual_main([*args, '--no-preview'])
  ####
  assert list(tmp_path.iterdir()) == [previous]
  assert previous.read_text(encoding='utf-8') == 'previous'

  def fail(*args, **kwargs):
    raise OSError('preview failed')
  ####

  monkeypatch.setattr(_visual_regions, 'write_interactive_product_gallery', fail)
  unrelated = previous.rename(tmp_path / 'unrelated.html')
  with pytest.raises(SystemExit):
    visual_main(args)
  ####
  assert list(tmp_path.iterdir()) == [unrelated]
####


def test_visual_partition_binds_exact_state_and_keeps_raw_export(tmp_path, capsys) -> None:
  args = ['--config', str(REGION_CONFIG), '--output-dir', str(tmp_path), '--no-preview', '--time-s', '3.25']
  assert visual_main(['--regions', *args]) == 0
  raw = {p: p.read_bytes() for p in tmp_path.iterdir()}
  source = AxisymmetricZoneFieldResult.model_validate_json(raw[tmp_path / 'visual_regions.json'])
  assert 'regions overlap' in capsys.readouterr().err

  assert visual_main(['--partition', *args, '--sample-xr', '0.01', '0.01']) == 0
  captured = capsys.readouterr()
  assert 'regions overlap' not in captured.err
  assert {Path(line).name for line in captured.out.splitlines()} == {
    'visual_partition.json', 'visual_partition.csv', 'visual_partition_case.json',
  }
  assert not (tmp_path / 'visual_partition.html').exists()
  assert all(path.read_bytes() == data for path, data in raw.items())

  data = (tmp_path / 'visual_partition.json').read_bytes()
  partition = region_partition.RegionPartition.model_validate_json(data)
  assert json.loads(data) == partition.model_dump(mode='json')
  record = json.loads((tmp_path / 'visual_partition_case.json').read_bytes())
  assert record['case'] == json.loads(REGION_CONFIG.read_bytes())
  assert record['assessment'] == json.loads(raw[tmp_path / 'visual_regions_case.json'])['assessment']
  assert record['assessment']['zone_count'] == len(source.zones) == 6
  assert len(partition.zones) == 7
  assert record['model_id'] == partition.model_id
  assert record['boundary_rule'] == partition.boundary_rule
  assert record['source_result_id'] == partition.source_result_id == source.metadata.result_id
  assert record['source_snapshot_id'] == partition.source_snapshot_id == source.metadata.snapshot.snapshot_id
  assert record['time_s'] == source.metadata.snapshot.time_s == 3.25
  assert record['source_result_digest_sha256'] == partition.source_result_digest_sha256 == canonical_digest(source)
  assert record['partition_digest_sha256'] == canonical_digest(partition)
  assert record['sample'] == {
    'x_m': 0.01, 'r_m': 0.01, 'status': 'inside',
    'zone': partition.zones[0].model_dump(mode='json'),
  }
  with (tmp_path / 'visual_partition.csv').open(encoding='utf-8', newline='') as stream:
    rows = zip(csv.DictReader(stream), partition.zones, strict=True)
    for priority, (row, zone) in enumerate(rows, start=1):
      assert int(row['zone_priority']) == priority
      for key in ('case_id', 'model_id', 'boundary_rule', 'source_result_id', 'source_snapshot_id', 'source_result_digest_sha256',
                  'partition_digest_sha256', 'time_s', 'provider_id', 'model_lineage_id', 'output_frame_id', 'axis_definition'):
        assert row[key] == str(record[key])
      ####
      values = zone.model_dump(mode='json')
      assert json.loads(row['polygon_xr_m_json']) == values.pop('polygon_xr_m')
      for key, value in values.items():
        assert row[key] == ('' if value is None else str(value))
      ####
    ####
  ####
####


def test_visual_partition_preview_embeds_the_exact_partition(tmp_path, monkeypatch) -> None:
  monkeypatch.setitem(sys.modules, 'matplotlib', None)
  assert visual_main(['--partition', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path)]) == 0
  html = (tmp_path / 'visual_partition.html').read_text(encoding='utf-8')
  payload = json.loads(html.split('<script id="cases" type="application/json">', 1)[1].split('</script>', 1)[0])
  case, = payload
  assert case['partition'] == json.loads((tmp_path / 'visual_partition.json').read_bytes())
  assert case['case'] == json.loads(REGION_CONFIG.read_bytes())
  assert canonical_digest(case['field']) == case['partition']['source_result_digest_sha256']
  assert 'sample' not in json.loads((tmp_path / 'visual_partition_case.json').read_bytes())
####


@pytest.mark.parametrize('x,r', [(10.0, 0.0), (0.01, 1.0), (-1.0, 0.0)])
def test_visual_partition_reports_outside_without_extrapolation(tmp_path, x, r) -> None:
  assert visual_main([
    '--partition', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path),
    '--sample-xr', str(x), str(r), '--no-preview',
  ]) == 0
  record = json.loads((tmp_path / 'visual_partition_case.json').read_bytes())
  assert record['sample'] == {'x_m': x, 'r_m': r, 'status': 'outside', 'zone': None}
####


def test_visual_partition_cartesian_query_records_coordinates_and_revolved_radius(tmp_path) -> None:
  assert visual_main([
    '--partition', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path),
    '--sample-xyz', '2.3', '-0.06', '0.08', '--no-preview',
  ]) == 0
  partition = json.loads((tmp_path / 'visual_partition.json').read_bytes())
  record = json.loads((tmp_path / 'visual_partition_case.json').read_bytes())
  assert record['sample'] == {
    'x_m': 2.3, 'y_m': -0.06, 'z_m': 0.08, 'r_m': 0.1,
    'status': 'inside', 'zone': partition['zones'][5],
  }
####


@pytest.mark.parametrize('options', [
  ['--regions', '--partition'], ['--sample-xr', '0', '0'], ['--regions', '--sample-xr', '0', '0'],
  ['--partition', '--sample-xr', 'NaN', '0'], ['--partition', '--sample-xr', '0', 'inf'],
  ['--partition', '--sample-xr', '1e999', '0'], ['--partition', '--sample-xr', '0'],
  ['--partition', '--channel', 'mach'], ['--partition', '--ring-segments', '24'],
  ['--partition', '--maximum-section-count', '8'],
  ['--sample-xyz', '0', '0', '0'], ['--regions', '--sample-xyz', '0', '0', '0'],
  ['--partition', '--sample-xr', '0', '0', '--sample-xyz', '0', '0', '0'],
  ['--partition', '--sample-xyz', '0', 'nan', '0'],
])
def test_visual_partition_rejects_incompatible_or_nonfinite_arguments(tmp_path, options) -> None:
  with pytest.raises(SystemExit) as error:
    visual_main([*options, '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path)])
  ####
  assert error.value.code == 2
  assert not list(tmp_path.iterdir())
####


@pytest.mark.parametrize('change,reason', [
  ({'ambient_pressure_Pa': 17342.37451543349}, 'no-pressure-mismatch'),
  ({'ambient_pressure_Pa': 100000.0}, 'numerical_failure'),
  ({'expansion_characteristics': 4, 'compression_characteristics': 2, 'ambient_pressure_Pa': 20402.793547568814}, 'Partition requires'),
])
def test_visual_partition_rejects_unsupported_sources_without_fallback(tmp_path, capsys, change, reason) -> None:
  config = tmp_path / 'unsupported.json'
  config.write_text(json.dumps(json.loads(REGION_CONFIG.read_bytes()) | change), encoding='utf-8')
  output = tmp_path / 'result'
  with pytest.raises(SystemExit) as error:
    visual_main(['--partition', '--config', str(config), '--output-dir', str(output), '--no-preview'])
  ####
  assert error.value.code == 2
  assert reason in capsys.readouterr().err
  assert not output.exists()
####


@pytest.mark.parametrize('suffix', ['.json', '.csv', '_case.json', '.html'])
def test_visual_partition_rejects_existing_files_even_without_preview(tmp_path, suffix) -> None:
  previous = tmp_path / f'visual_partition{suffix}'
  previous.write_text('previous', encoding='utf-8')
  with pytest.raises(SystemExit):
    visual_main(['--partition', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path), '--no-preview'])
  ####
  assert list(tmp_path.iterdir()) == [previous]
  assert previous.read_text(encoding='utf-8') == 'previous'
####


def test_visual_partition_stages_preview_before_publication(tmp_path, monkeypatch) -> None:
  def fail(path, *args):
    path.write_text('partial', encoding='utf-8')
    raise OSError('preview failed')
  ####

  monkeypatch.setattr(region_partition, 'write_partition_viewer', fail)
  with pytest.raises(SystemExit):
    visual_main(['--partition', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path)])
  ####
  assert not list(tmp_path.iterdir())
####


def test_visual_washed_csv_and_viewer_preserve_cartesian_states(tmp_path, monkeypatch) -> None:
  monkeypatch.setitem(sys.modules, 'matplotlib', None)
  case = WashedCase.model_validate_json(WASHED_CONFIG.read_bytes())
  partition = case.solve()
  point = partition.zones[-1].position_m
  assert point[1] > 0
  assert visual_main([
    '--washed', '--config', str(WASHED_CONFIG), '--output-dir', str(tmp_path),
    '--sample-xyz', *map(str, point),
  ]) == 0
  assert {p.name for p in tmp_path.iterdir()} == {
    'visual_washed.json', 'visual_washed.csv', 'visual_washed_case.json', 'visual_washed.html',
  }
  data = json.loads((tmp_path / 'visual_washed.json').read_bytes())
  assert data == partition.model_dump(mode='json')
  record = json.loads((tmp_path / 'visual_washed_case.json').read_bytes())
  assert record['case'] == case.model_dump(mode='json')
  assert record['partition_digest_sha256'] == canonical_digest(partition)
  assert record['sample'] == {
    'x_m': point[0], 'y_m': point[1], 'z_m': point[2],
    'status': 'inside', 'zone': data['zones'][-1],
  }
  html = (tmp_path / 'visual_washed.html').read_text(encoding='utf-8')
  assert json.loads(html.split('<script id="cases" type="application/json">', 1)[1].split('</script>', 1)[0]) == [data]
  with (tmp_path / 'visual_washed.csv').open(encoding='utf-8', newline='') as stream:
    for row, zone in zip(csv.DictReader(stream), data['zones'], strict=True):
      for name in ('case_id', 'model_id', 'output_frame_id', 'applicability', 'boundary_rule', 'termination', 'source_definition_digest_sha256'):
        assert row[name] == data[name] == record[name]
      ####
      assert row['partition_digest_sha256'] == record['partition_digest_sha256']
      assert [float(row[key]) for key in ('x_m', 'y_m', 'z_m')] == zone['position_m']
      assert [float(row[key]) for key in ('vx_mps', 'vy_mps', 'vz_mps')] == zone['velocity_mps']
      assert [float(row[key]) for key in ('ambient_vx_mps', 'ambient_vy_mps', 'ambient_vz_mps')] == zone['ambient_velocity_mps']
      for key, value in zone.items():
        if key not in ('position_m', 'velocity_mps', 'ambient_velocity_mps'):
          assert row[key] == ('' if value is None else str(value))
        ####
      ####
    ####
  ####
####


def test_visual_washed_outside_and_no_preview(tmp_path) -> None:
  assert visual_main([
    '--washed', '--config', str(WASHED_CONFIG), '--output-dir', str(tmp_path),
    '--sample-xyz', '-100', '0', '0', '--no-preview',
  ]) == 0
  assert not (tmp_path / 'visual_washed.html').exists()
  record = json.loads((tmp_path / 'visual_washed_case.json').read_bytes())
  assert record['sample'] == {'x_m': -100., 'y_m': 0., 'z_m': 0., 'status': 'outside', 'zone': None}
####


def test_washed_html_escapes_embedded_script_and_keeps_multiple_cases() -> None:
  first = load_washed_partition(WASHED_CONFIG)
  other = first.model_copy(update={'case_id': '</script><script>alert(1)</script>'})
  html = _visual_washed.render_washed_html((first, other))
  assert other.case_id not in html
  payload = json.loads(html.split('<script id="cases" type="application/json">', 1)[1].split('</script>', 1)[0])
  assert payload == [first.model_dump(mode='json'), other.model_dump(mode='json')]
####


@pytest.mark.parametrize('options', [
  ['--regions'], ['--partition'], ['--time-s', '0'], ['--sample-xr', '0', '0'],
  ['--sample-xyz', '0', '0', 'inf'], ['--sample-xyz', 'nan', '1', '2'], ['--sample-xyz', '1', '2'],
  ['--ring-segments', '8'], ['--channel', 'mach'], ['--maximum-section-count', '16'],
])
def test_visual_washed_rejects_incompatible_or_nonfinite_arguments(tmp_path, options) -> None:
  with pytest.raises(SystemExit) as error:
    visual_main(['--washed', *options, '--config', str(WASHED_CONFIG), '--output-dir', str(tmp_path)])
  ####
  assert error.value.code == 2
  assert not list(tmp_path.iterdir())
####


def test_visual_washed_rejects_nozzle_case_without_fallback(tmp_path) -> None:
  with pytest.raises(SystemExit) as error:
    visual_main(['--washed', '--config', str(REGION_CONFIG), '--output-dir', str(tmp_path)])
  ####
  assert error.value.code == 2
  assert not list(tmp_path.iterdir())
####


def test_visual_washed_blocks_pressure_mismatch_before_export(tmp_path, capsys) -> None:
  case = json.loads(WASHED_CONFIG.read_bytes())
  case['ambient']['pressure_Pa'] *= 0.5
  config = tmp_path / 'mismatch.json'
  config.write_text(json.dumps(case), encoding='utf-8')
  output = tmp_path / 'output'
  with pytest.raises(SystemExit) as error:
    visual_main(['--washed', '--config', str(config), '--output-dir', str(output)])
  ####
  assert error.value.code == 2
  assert 'pressure matched' in capsys.readouterr().err
  assert not output.exists()
####


def test_visual_washed_rejects_stale_preview_and_stages_before_publication(tmp_path, monkeypatch) -> None:
  args = ['--washed', '--config', str(WASHED_CONFIG), '--output-dir', str(tmp_path)]
  previous = tmp_path / 'visual_washed.html'
  previous.write_text('previous', encoding='utf-8')
  with pytest.raises(SystemExit):
    visual_main([*args, '--no-preview'])
  ####
  assert list(tmp_path.iterdir()) == [previous]
  assert previous.read_text(encoding='utf-8') == 'previous'

  def fail(partitions):
    raise OSError('preview failed')
  ####

  monkeypatch.setattr(_visual_washed, 'render_washed_html', fail)
  unrelated = previous.rename(tmp_path / 'unrelated.html')
  with pytest.raises(SystemExit):
    visual_main(args)
  ####
  assert list(tmp_path.iterdir()) == [unrelated]
####


def test_signature_cli_writes_file_driven_outputs(tmp_path: Path) -> None:
  output_dir = tmp_path / 'signature'
  assert signature_main([
    '--asset', str(ROOT / 'fixtures/products/signature_asset_v1.json'),
    '--request', str(ROOT / 'fixtures/products/signature_request_v1.json'),
    '--output-dir', str(output_dir),
    '--no-plots',
  ]) == 0
  assert (output_dir / 'signature_result.json').is_file()
  assert (output_dir / 'signature_result.csv').is_file()
####


def test_signature_cli_accepts_prescribed_time_slices(tmp_path: Path) -> None:
  output_dir = tmp_path / 'signature-time'
  assert signature_main([
    '--asset', str(ROOT / 'fixtures/products/signature_time_asset_v1.json'),
    '--request', str(ROOT / 'fixtures/products/signature_time_request_v1.json'),
    '--output-dir', str(output_dir),
    '--time-s', '0.5',
    '--time-model', 'prescribed_transient',
    '--no-plots',
  ]) == 0
  assert (output_dir / 'signature_result.json').is_file()
  assert (output_dir / 'signature_result.csv').is_file()
####


def test_validity_cli_writes_pressure_matrix_outputs(tmp_path: Path) -> None:
  output_dir = tmp_path / 'validity'
  assert validity_main(['--output-dir', str(output_dir)]) == 0
  assert (output_dir / 'validity_report.json').is_file()
  assert (output_dir / 'validity_report.csv').is_file()
####


def test_train_cli_uses_actual_profiles_for_samples_and_cell_fluxes(tmp_path) -> None:
  import numpy as np

  settings = json.loads((ROOT / 'fixtures/products/visual_train_v1.json').read_bytes())
  settings['march'].update(rings=16, max_cells=2)
  config = tmp_path / 'train.json'
  config.write_text(json.dumps(settings), encoding='utf-8')
  destination = tmp_path / 'output'
  args = ['--train', '--config', str(config), '--output-dir', str(destination)]
  assert visual_main([*args, '--sample-xyz', '2.3', '.06', '.08']) == 0
  record = json.loads((destination / 'visual_train.json').read_bytes())
  assert record['stop'] == 'max-cell-limit' and not record['production_claim_allowed']
  assert record['shock_train_end_x_m'] is record['supersonic_core_end_x_m'] is record['thermal_plume_end_x_m'] is None
  assert record['output_frame_id'] == 'straight-axisymmetric-xr'
  point = record['sample']
  zone = point['zone']
  assert point['status'] == 'inside' and point['r_m'] == .1 and zone['cell_index'] == 2
  with (destination / 'visual_train.csv').open(encoding='utf-8', newline='') as stream:
    table = list(csv.DictReader(stream))
  ####
  assert len(table) == len(record['cells']) == 2
  assert table[0]['end_station'] == table[1]['start_station']
  with np.load(destination / 'visual_train.npz', allow_pickle=False) as profiles:
    assert profiles['outer_radius_m'].shape == (record['station_count'], 16)
    for name in ('density_kgpm3', 'static_pressure_Pa', 'static_temperature_K', 'mach', 'axial_velocity_mps', 'radial_velocity_mps'):
      assert profiles[name][zone['station_index'], zone['ring_index']] == zone[name]
    ####
    for row in table:
      for name in ('mass_flow_kgps', 'axial_thrust_N', 'energy_flow_W'):
        assert profiles[name][int(row['end_station'])] == float(row['outlet_'+name])
      ####
    ####
    assert max(profiles['max_relative_errors']) < 1.e-12
  ####
  html = (destination / 'visual_train.html').read_text(encoding='utf-8')
  assert '/* TRAIN_DATA */' not in html
  data = json.loads(html.split('id="train-data">')[1].split('</script>')[0])
  assert data['cases'] == [dict(record, plot=0)]
  assert len(data['plots']) == 1
  lo, hi, _ = data['plots'][0]['pressure']
  assert 0 < 1 + .01*math.sinh(lo) < 1 < 1 + .01*math.sinh(hi)
  with pytest.raises(SystemExit):
    visual_main([*args, '--no-preview'])
  ####
  assert (destination / 'visual_train.html').read_text(encoding='utf-8') == html
####


def test_train_cli_keeps_partial_prefix_and_rejects_unusable_input(tmp_path) -> None:
  from exhaust_plume.products._visual_train import render_train_html

  html = render_train_html([{'case_id': '</script><em>unsafe'}], [])
  assert '</script><em>' not in html
  settings = json.loads((ROOT / 'fixtures/products/visual_train_v1.json').read_bytes())
  settings['march'].update(max_steps=2)
  config = tmp_path / 'train.json'
  config.write_text(json.dumps(settings), encoding='utf-8')
  destination = tmp_path / 'output'
  assert visual_main(['--train', '--config', str(config), '--output-dir', str(destination),
                      '--sample-xr', '1', '0', '--no-preview']) == 0
  assert not (destination / 'visual_train.html').exists()
  record = json.loads((destination / 'visual_train.json').read_bytes())
  assert record['stop'] == 'step-limit' and record['cells'] == [] and record['station_count'] == 3
  assert record['sample']['status'] == 'outside' and record['sample']['zone'] is None
  for opts in (['--time-s', '0'], ['--washed'], ['--channel', 'mach'], ['--sample-xr', '0', 'nan']):
    with pytest.raises(SystemExit):
      visual_main(['--train', '--config', str(config), '--output-dir', str(tmp_path / 'bad'), *opts])
    ####
  ####
  settings['first_cell']['ambient_pressure_Pa'] = record['exit_state']['static_pressure_Pa']
  config.write_text(json.dumps(settings), encoding='utf-8')
  with pytest.raises(SystemExit):
    visual_main(['--train', '--config', str(config), '--output-dir', str(tmp_path / 'bad')])
  ####
  assert not (tmp_path / 'bad').exists()
####
