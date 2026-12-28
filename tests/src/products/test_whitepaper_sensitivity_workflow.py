from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from math import exp, isclose


REPO_ROOT = Path(__file__).resolve().parents[3]
GENERATOR = REPO_ROOT / 'scripts' / 'generate_whitepaper_sensitivity.py'


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()
####


def _manifest_path(path_value: str) -> Path:
  path = Path(path_value)
  return path if path.is_absolute() else REPO_ROOT / path
####


def test_whitepaper_sensitivity_generation_is_source_bound(tmp_path: Path) -> None:
  output = tmp_path / 'whitepaper-sensitivity'
  env = os.environ.copy()
  # Honor an explicit Matplotlib cache, including prebuilt font lists on
  # headless hosts where macOS font discovery can return no inventory.
  env.setdefault('MPLCONFIGDIR', str(tmp_path / 'matplotlib-cache'))
  subprocess.run(
    [sys.executable, str(GENERATOR), '--output-dir', str(output)],
    cwd=REPO_ROOT,
    env=env,
    check=True,
    capture_output=True,
    text=True,
  )

  manifest = json.loads((output / 'sensitivity_manifest.json').read_text(encoding='utf-8'))
  assert manifest['schema'] == 'exhaust-plume.whitepaper.sensitivity-manifest@2'
  assert manifest['command'] == 'python scripts/generate_whitepaper_sensitivity.py'
  lock_path = REPO_ROOT / 'docs/whitepaper/requirements.lock'
  assert manifest['runtime']['requirements_lock'] == {
    'path': 'docs/whitepaper/requirements.lock',
    'sha256': _sha256(lock_path),
  }
  for name in ('matplotlib', 'pydantic', 'PyYAML', 'scipy'):
    assert manifest['runtime']['dependencies'][name] == importlib.metadata.version(name)
  ####
  assert manifest['runtime']['numpy'] == importlib.metadata.version('numpy')
  assert any(
    record['path'] == 'docs/whitepaper/requirements.lock' and record['sha256'] == _sha256(lock_path)
    for record in manifest['implementation_sources']
  )
  assert manifest['git']['revision']
  assert isinstance(manifest['git']['dirty'], bool)
  assert manifest['repository_state_capture'] == 'before_output_generation'
  for record in (*manifest['inputs'], *manifest['implementation_sources']):
    path = _manifest_path(record['path'])
    assert path.is_file()
    assert _sha256(path) == record['sha256']
  ####
  for record in manifest['artifacts']:
    path = _manifest_path(record['path'])
    assert path.is_file()
    assert _sha256(path) == record['sha256']
    if path.suffix == '.csv':
      csv_bytes = path.read_bytes()
      assert b'\r' not in csv_bytes
      assert csv_bytes.endswith(b'\n')
    ####
  ####

  artifact_names = {Path(item['path']).name for item in manifest['artifacts']}
  assert artifact_names == {
    'curved_ode_refinement.csv',
    'curved_ode_station_differences.csv',
    'curved_ode_refinement.png',
    'curved_integral_parameter_sensitivity.csv',
    'curved_integral_parameter_station_differences.csv',
    'curved_integral_parameter_sensitivity.png',
    'gray_transfer_parameter_sensitivity.csv',
    'gray_transfer_parameter_sensitivity.png',
    'gray_signature_sampling_sensitivity.csv',
    'gray_signature_sampling_sensitivity.png',
    'fpa_spectral_quadrature_sensitivity.csv',
    'fpa_spectral_quadrature_samples.csv',
    'fpa_spectral_quadrature_sensitivity.png',
  }

  with (output / 'curved_integral_parameter_sensitivity.csv').open(encoding='utf-8', newline='') as stream:
    parameter_rows = list(csv.DictReader(stream))
  ####
  expected_parameters = {
    'entrainment_kgpspm',
    'source.temperature_K',
    'source.specific_heat_JpkgK',
    'source.gas_constant_JpkgK',
    'ambient.temperature_K',
    'ambient.specific_heat_JpkgK',
    'ambient.gas_constant_JpkgK',
  }
  expected_metrics = {
    'mass_flow_kgps',
    'momentum_magnitude_N',
    'speed_mps',
    'temperature_K',
    'radius_m',
    'exhaust_mass_fraction_1',
  }
  assert len(parameter_rows) == len(expected_parameters) * 3 * len(expected_metrics)
  assert {row['parameter'] for row in parameter_rows} == expected_parameters
  assert {row['metric'] for row in parameter_rows} == expected_metrics
  assert {row['termination'] for row in parameter_rows} == {'DOMAIN_LIMIT'}
  for row in parameter_rows:
    expected_multipliers = {'0.5', '1.0', '2.0'} if row['parameter'] == 'entrainment_kgpspm' else {'0.9', '1.0', '1.1'}
    assert row['parameter_multiplier_1'] in expected_multipliers
    if row['parameter_multiplier_1'] == '1.0':
      assert float(row['endpoint_difference']) == 0.0
      assert float(row['maximum_absolute_station_difference']) == 0.0
    ####
  ####

  with (output / 'curved_integral_parameter_station_differences.csv').open(
    encoding='utf-8', newline='',
  ) as stream:
    parameter_station_rows = list(csv.DictReader(stream))
  ####
  assert len(parameter_station_rows) == len(expected_parameters) * 3 * 81
  assert {row['parameter'] for row in parameter_station_rows} == expected_parameters
  assert {row['station_index'] for row in parameter_station_rows} == {str(index) for index in range(81)}
  assert all(
    float(row[field]) == 0.0
    for row in parameter_station_rows
    if row['parameter_multiplier_1'] == '1.0'
    for field in (
      'mass_flow_kgps_difference',
      'momentum_magnitude_N_difference',
      'speed_mps_difference',
      'temperature_K_difference',
      'radius_m_difference',
      'exhaust_mass_fraction_1_difference',
    )
  )
  parameter_experiment = manifest['experiments']['curved_parameter_sensitivity']
  assert parameter_experiment['requested_station_count'] == 81
  assert parameter_experiment['numerical_controls_fixed']
  assert 'not literature-based material bounds' in parameter_experiment['range_rationale']
  assert 'no probabilistic' in parameter_experiment['claim_ceiling']
  entrainment_mass = next(
    row for row in parameter_rows
    if row['parameter'] == 'entrainment_kgpspm'
    and row['parameter_multiplier_1'] == '2.0'
    and row['metric'] == 'mass_flow_kgps'
  )
  assert isclose(float(entrainment_mass['varied_endpoint']), 6.6, rel_tol=0.0, abs_tol=1.0e-12)

  with (output / 'curved_ode_refinement.csv').open(encoding='utf-8', newline='') as stream:
    ode_rows = list(csv.DictReader(stream))
  ####
  assert {row['record_type'] for row in ode_rows} == {
    'trajectory_difference',
    'integrated_balance_residual',
  }
  trajectory_rows = [row for row in ode_rows if row['record_type'] == 'trajectory_difference']
  assert len(trajectory_rows) == 5 * 7
  assert {row['termination'] for row in trajectory_rows} == {'DOMAIN_LIMIT'}
  assert all(float(row['max_abs_difference']) >= 0.0 for row in trajectory_rows)
  balance_rows = [row for row in ode_rows if row['record_type'] == 'integrated_balance_residual']
  assert len(balance_rows) == 5 * 4
  assert max(float(row['balance_residual']) for row in balance_rows if row['unit'] == 'W') < 1.0e-5

  with (output / 'gray_transfer_parameter_sensitivity.csv').open(encoding='utf-8', newline='') as stream:
    gray_rows = list(csv.DictReader(stream))
  ####
  assert len(gray_rows) == 3 * 5 * 4 * 3
  assert {row['hit'] for row in gray_rows} == {'True', 'False'}
  for row in gray_rows:
    tau = float(row['optical_depth_1'])
    transmission = float(row['background_transmittance_1'])
    assert isclose(transmission, exp(-tau), rel_tol=1.0e-12, abs_tol=1.0e-15)
  ####

  with (output / 'gray_signature_sampling_sensitivity.csv').open(encoding='utf-8', newline='') as stream:
    sampling_rows = list(csv.DictReader(stream))
  ####
  assert len(sampling_rows) == 5 * 2 * 3
  assert {row['transverse_sample_count'] for row in sampling_rows} == {'5', '9', '17', '33', '65'}
  assert all(row['mask_matches_reference'] == 'True' for row in sampling_rows)

  with (output / 'fpa_spectral_quadrature_sensitivity.csv').open(encoding='utf-8', newline='') as stream:
    fpa_rows = list(csv.DictReader(stream))
  ####
  assert len(fpa_rows) == 7 * 2
  assert {row['wavelength_node_count'] for row in fpa_rows} == {'3', '5', '9', '17', '33', '65', '129'}
  assert all(row['valid'] == 'True' and row['saturated'] == 'True' for row in fpa_rows)
  assert all(float(row['quad_estimated_abs_error_e']) < float(row['absolute_difference_e']) for row in fpa_rows)
  observed_orders = [
    float(row['observed_order_from_previous_grid_1'])
    for row in fpa_rows
    if row['observed_order_from_previous_grid_1']
  ]
  assert len(observed_orders) == 12
  assert all(abs(order - 2.0) < 0.025 for order in observed_orders)

  with (output / 'fpa_spectral_quadrature_samples.csv').open(encoding='utf-8', newline='') as stream:
    spectral_rows = list(csv.DictReader(stream))
  ####
  assert len(spectral_rows) == 4 * sum((3, 5, 9, 17, 33, 65, 129))
####


def test_manifest_captures_git_state_before_generation_writes(tmp_path: Path, monkeypatch) -> None:
  repo = tmp_path / 'snapshot'
  repo.mkdir()
  generator_spec = importlib.util.spec_from_file_location('whitepaper_sensitivity_generator', GENERATOR)
  assert generator_spec is not None and generator_spec.loader is not None
  generator = importlib.util.module_from_spec(generator_spec)
  generator_spec.loader.exec_module(generator)
  monkeypatch.setattr(generator, 'REPO_ROOT', repo)
  script_path = repo / 'scripts' / 'generate_whitepaper_sensitivity.py'
  monkeypatch.setattr(generator, '__file__', str(script_path))

  case_path = repo / 'fixtures' / 'whitepaper' / 'figure_cases_v1.json'
  study_path = repo / 'fixtures' / 'whitepaper' / 'sensitivity_cases_v1.json'
  case_path.parent.mkdir(parents=True)
  case_path.write_text(
    json.dumps({'curved_integral': {}, 'gray_optics': {}, 'fpa': {}}),
    encoding='utf-8',
  )
  study_path.write_text(
    json.dumps({
      'case_id': 'manifest-capture-test',
      'curved_ode': {},
      'curved_parameter_sensitivity': {},
      'gray_transfer': {},
      'signature_sampling': {},
      'spectral_quadrature': {},
    }),
    encoding='utf-8',
  )
  monkeypatch.setattr(generator, 'CASE_PATH', case_path)
  monkeypatch.setattr(generator, 'STUDY_PATH', study_path)

  source_paths = (
    script_path,
    repo / 'src/exhaust_plume/models/plume/curved_plume_solver.py',
    repo / 'src/exhaust_plume/models/plume/curved_plume_closures.py',
    repo / 'src/exhaust_plume/models/plume/curved_plume_state.py',
    repo / 'src/exhaust_plume/radiation/gray.py',
    repo / 'src/exhaust_plume/radiation/planck.py',
    repo / 'src/exhaust_plume/geometry/ray_intervals.py',
    repo / 'src/exhaust_plume/contracts/ray_transfer_v1.py',
    repo / 'src/exhaust_plume/providers/gray_ray_transfer.py',
    repo / 'src/exhaust_plume/products/model_signature.py',
    repo / 'src/exhaust_plume/products/model_visualization.py',
    repo / 'src/exhaust_plume/validation/measurement_operators.py',
    repo / 'src/exhaust_plume/validation/fpa_operators.py',
  )
  for path in source_paths:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'snapshot source: {path.name}\n', encoding='utf-8')
  ####

  subprocess.run(['git', 'init', '-q', str(repo)], check=True)
  subprocess.run(['git', 'add', '-A'], cwd=repo, check=True)
  subprocess.run(
    [
      'git', '-c', 'user.name=Whitepaper Test',
      '-c', 'user.email=whitepaper-test@example.invalid',
      'commit', '-qm', 'clean sensitivity manifest test snapshot',
    ],
    cwd=repo,
    check=True,
  )

  def fake_study(artifact_name: str):
    def write_artifact(output: Path, *_args, **_kwargs):
      path = output / artifact_name
      path.parent.mkdir(parents=True, exist_ok=True)
      path.write_text('test artifact\n', encoding='utf-8')
      return [path], {'test': True}
    ####
    return write_artifact
  ####

  monkeypatch.setattr(generator, '_curved_ode_study', fake_study('ode.csv'))
  monkeypatch.setattr(generator, '_curved_parameter_sensitivity', fake_study('parameters.csv'))
  monkeypatch.setattr(generator, '_gray_parameter_study', fake_study('gray.csv'))
  monkeypatch.setattr(generator, '_gray_signature_sampling_study', fake_study('sampling.csv'))
  monkeypatch.setattr(generator, '_fpa_spectral_study', fake_study('fpa.csv'))

  output = repo / 'docs' / 'whitepaper' / 'generated' / 'sensitivity'
  result = generator.generate(output)
  manifest = json.loads(result['manifest'].read_text(encoding='utf-8'))
  status = subprocess.run(
    ['git', 'status', '--porcelain', '--untracked-files=all'],
    cwd=repo,
    check=True,
    capture_output=True,
    text=True,
  ).stdout

  assert manifest['git']['dirty'] is False
  assert manifest['repository_state_capture'] == 'before_output_generation'
  assert status
####
