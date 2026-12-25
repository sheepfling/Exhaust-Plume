from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from exhaust_plume.radiation import PLANCK_C1_W_M2, PLANCK_C2_M_K

ROOT = Path(__file__).resolve().parents[3]


def test_fastrac_radiance_units_reproduce_reported_planck_equivalence() -> None:
  intake_path = ROOT / 'docs' / 'validation' / 'nasa_fastrac_2000_measurement_intake_v1.json'
  intake = json.loads(intake_path.read_text(encoding='utf-8'))
  screen = intake['planck_consistency_screen']

  assert screen['status'] == 'unit-consistency-screen-only'
  assert screen['bandpass_weighting_applied'] is False
  assert intake['provider_comparison_created'] is False
  assert intake['physical_validation_verified'] is False
  assert intake['production_claim_allowed'] is False

  wavelength_m = intake['spectral_response']['nominal_center_wavelength_nm'] * 1.0e-9
  conversion = screen['radiance_conversion']['multiply_by']
  derived_temperatures: list[float] = []
  for measurement, derived in zip(
    intake['radiance_estimates'],
    screen['channel_brightness_temperature_K'],
    strict=True,
  ):
    radiance_si = measurement['reported_spectral_radiance'] * conversion
    assert derived['channel'] == measurement['channel']
    assert radiance_si == pytest.approx(derived['radiance_W_m2_sr_m'], rel=1.0e-14)
    temperature = PLANCK_C2_M_K / (
      wavelength_m * math.log1p(PLANCK_C1_W_M2 / (wavelength_m**5 * radiance_si))
    )
    assert temperature == pytest.approx(derived['brightness_temperature_K'], abs=1.0e-9)
    derived_temperatures.append(temperature)
  ####

  mean_temperature = sum(derived_temperatures) / len(derived_temperatures)
  assert mean_temperature == pytest.approx(
    screen['mean_channel_brightness_temperature_K'],
    abs=1.0e-9,
  )
  assert mean_temperature == pytest.approx(
    screen['report_approximate_blackbody_temperature_K'],
    abs=1.0,
  )
####
