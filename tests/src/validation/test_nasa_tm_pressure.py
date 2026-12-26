"""Protect the nozzle-exit coordinate of the digitized mean pressure survey."""

from __future__ import annotations

import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

from scripts.digitize_nasa_tm_84521_centerline import DEFAULT_RELATIVE_DIR, digitize

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / DEFAULT_RELATIVE_DIR


def test_nasa_centerline_ticks_match_printed_labels_and_same_point_query():
  crop = SOURCE / 'plot_crop_printed_page_28.png'
  assert sha256(crop.read_bytes()).hexdigest() == 'f819eadd2d26f609f8ac68fb2f2e05a54d4a895f2e79aad64c93f58f22c4ce47'
  result = digitize(crop, .1, None)
  meta = result['metadata']
  axis = meta['axis_calibration']
  for x, pixel in ((0, 161.), (5, 315.), (15, 622.), (30, 1083.)):
    assert axis['x_pixel_intercept_for_x_over_d_zero']+axis['x_pixels_per_diameter']*x == pytest.approx(pixel, abs=2.)
  ####
  # A constant two-tick offset leaves a least-squares tick-spacing check unchanged.
  assert meta['first_centerline_peak_proxy']['x_over_d'] == pytest.approx(2.88266, abs=.00001)
  assert meta['first_post_peak_pressure_minimum']['x_over_d'] == pytest.approx(4.11913, abs=.00001)
  with (SOURCE / 'centerline_pressure_profile.csv').open(newline='') as stream:
    saved = list(csv.DictReader(stream))
  ####
  assert len(saved) == len(result['profile_rows']) == 320
  for new, old in zip(result['profile_rows'], saved, strict=True):
    assert new['x_over_d'] == pytest.approx(float(old['x_over_d']), abs=1.e-10)
    assert new['p_over_pa'] == pytest.approx(float(old['p_over_pa']), abs=1.e-9)
  ####
  comparison = json.loads((SOURCE / 'basic_shock_cell_comparison_candidate.json').read_bytes())
  assert comparison['source_data_sha256'] == sha256((SOURCE / 'pressure_extrema.csv').read_bytes()).hexdigest()
  assert comparison['pressure_amplitude_diagnostic']['query_x_over_d'] == pytest.approx(meta['first_post_peak_pressure_minimum']['x_over_d'])
  assert comparison['predicted_feature']['feature_residual_x_over_d'] == pytest.approx(2.10277, abs=1.e-5)
  assert not comparison['acceptance']['production_claim_allowed']
####
