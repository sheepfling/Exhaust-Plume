from __future__ import annotations

from pathlib import Path

import pytest

from exhaust_plume.products import signature_cli, visual_cli
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products.signature_cli import main as signature_main
from exhaust_plume.products.visual_cli import main as visual_main
from exhaust_plume.validation.cli import main as validity_main

ROOT = Path(__file__).resolve().parents[3]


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
