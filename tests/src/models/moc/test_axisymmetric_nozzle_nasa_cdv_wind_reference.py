"""Check the provenance and numerical integrity of the NASA WIND CDV fixture.

This test validates the imported reference artifact and its published analytic
centerline comparison. It does not compare the project's Euler solver to WIND.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest


_FIXTURE_DIR = Path(__file__).resolve().parents[3] / 'fixtures' / 'validity'
_ANALYTIC_PATH = _FIXTURE_DIR / 'nasa_cdv_supersonic_centerline_v1.json'
_DATASETS = {
  'coarse': (
    51,
    31,
    '4390a63f67f499ef839a1836b8a7b3cc3d34623563a18c0db44d06979a4c2e15',
    'e166d34cfc651d693b66b86f8cb3e8c142ac916f4817213fede9774d926e06fb',
  ),
  'medium': (
    101,
    61,
    'f5d5a60ee6648edae537269e4b92f75a6849389eab9693909dc2fb5f84db9a86',
    'd7c51d7183eb38400ab630eb4f8d83dc712ab1eb68e005b9700571b1449c52c8',
  ),
  'fine': (
    201,
    121,
    '693a7839d77710d84d21c16380f94d32d704a95a5f16c80c8d421045dd244919',
    '1adfd0027944f632d1445d063c1019a721e8c71ac9a461b53abaa1e0754a9548',
  ),
}


@pytest.mark.parametrize('grid_name', ('coarse', 'medium', 'fine'))
def test_nasa_cdv_wind_fixture_is_traceable_and_matches_its_reference_record(
  grid_name: str,
):
  axial_points, radial_points, solution_sha, grid_sha = _DATASETS[grid_name]
  stem = f'nasa_cdv_wind_cp16_{grid_name}_v1'
  metadata_path = _FIXTURE_DIR / f'{stem}.json'
  arrays_path = _FIXTURE_DIR / f'{stem}.npz'
  metadata = json.loads(metadata_path.read_text())
  fixture = metadata['fixture_artifact']
  payload = arrays_path.read_bytes()
  assert len(payload) == fixture['bytes']
  assert hashlib.sha256(payload).hexdigest() == fixture['sha256']
  assert fixture['filename'] == arrays_path.name
  assert metadata['source']['solution_sha256'] == solution_sha
  assert metadata['source']['grid_sha256'] == grid_sha
  assert metadata['not_experimental_validation'] is True
  assert metadata['not_plume_validation'] is True
  assert metadata['production_claim_allowed'] is False
  assert fixture['not_project_solver_comparison'] is True
  assert metadata['source_format']['grid_dimensions_i_j'] == [
    axial_points,
    radial_points,
  ]

  with np.load(arrays_path) as arrays:
    x_inches = arrays['x_inches']
    radius_inches = arrays['radius_inches']
    density = arrays['density_kg_m3']
    momentum_x = arrays['momentum_x_kg_m2_s']
    momentum_r = arrays['momentum_r_kg_m2_s']
    momentum_theta = arrays['momentum_theta_kg_m2_s']
    total_energy = arrays['total_energy_density_j_m3']
  ####

  assert x_inches.shape == (axial_points,)
  assert radius_inches.shape == (radial_points, axial_points)
  assert np.all(np.diff(x_inches) > 0.0)
  assert np.all(radius_inches[0] == 0.0)
  for field in (
    radius_inches,
    density,
    momentum_x,
    momentum_r,
    momentum_theta,
    total_energy,
  ):
    assert field.shape == (radial_points, axial_points)
    assert np.isfinite(field).all()
  ####
  assert np.all(density > 0.0)

  gamma = float(metadata['conditions']['specific_heat_ratio'])
  pressure = (gamma - 1.0) * (
    total_energy
    - 0.5
    * (
      momentum_x**2
      + momentum_r**2
      + momentum_theta**2
    )
    / density
  )
  assert np.isfinite(pressure).all()
  assert np.all(pressure > 0.0)

  speed_squared = (
    momentum_x**2 + momentum_r**2 + momentum_theta**2
  ) / density**2
  sound_speed = np.sqrt(gamma * pressure / density)
  mach = np.sqrt(speed_squared) / sound_speed

  analytic = json.loads(_ANALYTIC_PATH.read_text())
  reference_points = analytic['reference_points']
  reference_x = np.asarray([point['x_in'] for point in reference_points])
  reference_pressure_psi = np.asarray(
    [point['static_pressure_psi'] for point in reference_points]
  )
  reference_mach = np.asarray(
    [point['axial_mach'] for point in reference_points]
  )
  centerline = x_inches >= 5.0
  pressure_relative = (
    pressure[0, centerline] / 6894.757293168
    / np.interp(x_inches[centerline], reference_x, reference_pressure_psi)
    - 1.0
  )
  mach_relative = (
    mach[0, centerline]
    / np.interp(x_inches[centerline], reference_x, reference_mach)
    - 1.0
  )
  measured = {
    'pressure_rms_relative_error': float(
      np.sqrt(np.mean(pressure_relative**2))
    ),
    'pressure_max_relative_error': float(np.max(np.abs(pressure_relative))),
    'mach_rms_relative_error': float(np.sqrt(np.mean(mach_relative**2))),
    'mach_max_relative_error': float(np.max(np.abs(mach_relative))),
  }
  recorded = metadata['derived_reference'][
    'wind_vs_published_analytic_centerline_x5_to_10_in'
  ]
  for metric, value in measured.items():
    assert value == pytest.approx(recorded[metric], rel=1.0e-8, abs=1.0e-12)
  ####
####
