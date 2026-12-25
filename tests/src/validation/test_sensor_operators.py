from __future__ import annotations

import math

import pytest

from exhaust_plume.validation import (
  AtmosphericPathLayer,
  apply_atmospheric_path_transfer,
  apply_atmospheric_path_layers,
  compose_atmospheric_path_layers,
  integrate_bandpass_detector_rows,
  integrate_los_fov_spectrum,
  integrate_surface_radiance_to_intensity,
)


def test_atmospheric_path_transfer_keeps_path_radiance_explicit() -> None:
  result = apply_atmospheric_path_transfer(
    (1.0e-6, 2.0e-6),
    ((10.0, 20.0),),
    ((0.5, 0.25),),
    path_radiance=((1.0, 2.0),),
  )

  assert result.values == ((6.0, 7.0),)
  assert result.validity_mask == ((True, True),)
  assert result.source_semantics == 'source-plus-path-radiance'
  assert result.operator_id == 'op.atmosphere.path-transfer'
####


def test_atmospheric_path_transfer_invalid_rows_are_zeroed() -> None:
  result = apply_atmospheric_path_transfer(
    (1.0e-6, 2.0e-6),
    ((10.0, 20.0),),
    ((0.5, 0.25),),
    validity_mask=((True, False),),
  )

  assert result.values == ((5.0, 0.0),)
  assert result.validity_mask == ((True, False),)
####


def test_atmospheric_layers_compose_near_to_far_and_apply_path_radiance() -> None:
  wavelengths = (1.0e-6, 2.0e-6)
  layers = (
    AtmosphericPathLayer(
      source_function_w_sr_m=(1.0, 2.0),
      absorption_coefficient_per_m=(1.0, 1.0),
      length_m=1.0,
      layer_id='near-observer',
    ),
    AtmosphericPathLayer(
      source_function_w_sr_m=(3.0, 4.0),
      absorption_coefficient_per_m=(1.0, 1.0),
      length_m=1.0,
      layer_id='far-source',
    ),
  )

  transfer = compose_atmospheric_path_layers(wavelengths, layers)
  transmission = math.exp(-1.0)
  expected_path = tuple(
    (near + far * transmission) * (1.0 - transmission)
    for near, far in zip((1.0, 2.0), (3.0, 4.0), strict=True)
  )
  assert transfer.path_radiance_w_sr_m == pytest.approx(expected_path)
  assert transfer.transmittance == pytest.approx((math.exp(-2.0), math.exp(-2.0)))
  assert transfer.optical_depth == pytest.approx((2.0, 2.0))
  assert transfer.layer_ids == ('near-observer', 'far-source')

  applied = apply_atmospheric_path_layers(
    wavelengths,
    ((10.0, 20.0),),
    layers,
  )
  assert len(applied.values) == 1
  assert applied.values[0] == pytest.approx(tuple(
    source * math.exp(-2.0) + path
    for source, path in zip((10.0, 20.0), expected_path, strict=True)
  ))
  assert applied.source_semantics == 'source-plus-path-radiance'
  assert applied.validity_mask == ((True, True),)
####


def test_atmospheric_layers_reject_mismatched_wavelength_rows() -> None:
  with pytest.raises(ValueError, match='does not match wavelengths_m'):
    compose_atmospheric_path_layers(
      (1.0e-6, 2.0e-6),
      (
        AtmosphericPathLayer(
          source_function_w_sr_m=(1.0,),
          absorption_coefficient_per_m=(1.0,),
          length_m=1.0,
        ),
      ),
    )
  ####
####


def test_los_fov_average_selects_only_declared_view_rays() -> None:
  result = integrate_los_fov_spectrum(
    (1.0e-6, 2.0e-6),
    (
      (1.0, 0.0, 0.0),
      (math.cos(0.2), math.sin(0.2), 0.0),
      (0.0, 1.0, 0.0),
    ),
    ((2.0, 4.0), (4.0, 8.0), (100.0, 100.0)),
    observer_direction=(1.0, 0.0, 0.0),
    solid_angle_weights_sr=(0.25, 0.25, 1.0),
    fov_half_angle_rad=0.3,
  )

  assert result.values == pytest.approx((3.0, 6.0))
  assert result.validity_mask == (True, True)
  assert result.selected_ray_indices == (0, 1)
  assert result.selected_solid_angle_sr == pytest.approx(0.5)
  assert result.output_units == 'W m^-2 sr^-1 m^-1'
####


def test_los_fov_invalid_samples_cannot_be_used_as_valid_evidence() -> None:
  kwargs = {
    'observer_direction': (1.0, 0.0, 0.0),
    'solid_angle_weights_sr': (1.0, 1.0),
    'fov_half_angle_rad': 0.3,
    'validity_mask': ((True, True), (False, False)),
  }
  with pytest.raises(ValueError, match='invalid ray samples'):
    integrate_los_fov_spectrum(
      (1.0e-6, 2.0e-6),
      ((1.0, 0.0, 0.0), (math.cos(0.2), math.sin(0.2), 0.0)),
      ((2.0, 4.0), (4.0, 8.0)),
      **kwargs,
    )
  ####
  partial = integrate_los_fov_spectrum(
    (1.0e-6, 2.0e-6),
    ((1.0, 0.0, 0.0), (math.cos(0.2), math.sin(0.2), 0.0)),
    ((2.0, 4.0), (4.0, 8.0)),
    allow_partial_results=True,
    **kwargs,
  )
  assert partial.values == (0.0, 0.0)
  assert partial.validity_mask == (False, False)
####


def test_surface_radiance_projects_visible_area_into_radiant_intensity() -> None:
  result = integrate_surface_radiance_to_intensity(
    (1.0e-6, 2.0e-6),
    ('front', 'oblique', 'back', 'occluded'),
    (2.0, 4.0, 10.0, 1.0),
    (
      (1.0, 0.0, 0.0),
      (0.5, math.sqrt(0.75), 0.0),
      (-1.0, 0.0, 0.0),
      (1.0, 0.0, 0.0),
    ),
    ((5.0, 10.0), (2.0, 4.0), (99.0, 99.0), (1_000.0, 1_000.0)),
    observer_direction=(1.0, 0.0, 0.0),
    source_state_fingerprint='a' * 64,
    frame_id='source-frame',
    time_s=12.5,
    visibility_mask=(True, True, True, False),
    standard_uncertainty_W_m2_sr_m=(
      (1.0, 2.0),
      (0.5, 1.0),
      (3.0, 3.0),
      (100.0, 100.0),
    ),
  )

  assert result.radiant_intensity_W_sr_m == pytest.approx((14.0, 28.0))
  assert result.validity_mask == (True, True)
  assert result.projected_area_weights_m2 == pytest.approx((2.0, 2.0, 0.0, 0.0))
  assert result.standard_uncertainty_W_sr_m == pytest.approx(
    (math.sqrt(5.0), math.sqrt(20.0))
  )
  assert result.source_state_fingerprint == 'a' * 64
  assert result.frame_id == 'source-frame'
  assert result.time_s == 12.5
  assert result.operator_id == 'op.radiometry.surface-radiance-to-intensity'
  assert result.output_units == 'W sr^-1 m^-1'
####


def test_surface_radiance_invalid_visible_samples_fail_closed_by_wavelength() -> None:
  kwargs = {
    'wavelengths_m': (1.0e-6, 2.0e-6),
    'surface_element_ids': ('front-a', 'front-b'),
    'surface_areas_m2': (1.0, 1.0),
    'surface_normals': ((1.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    'spectral_radiance_W_m2_sr_m': ((2.0, 4.0), (6.0, 8.0)),
    'observer_direction': (1.0, 0.0, 0.0),
    'source_state_fingerprint': 'b' * 64,
    'frame_id': 'source-frame',
    'time_s': 0.0,
    'validity_mask': ((True, True), (False, True)),
  }
  with pytest.raises(ValueError, match='contains invalid radiance samples'):
    integrate_surface_radiance_to_intensity(**kwargs)
  ####

  partial = integrate_surface_radiance_to_intensity(
    **kwargs,
    allow_partial_results=True,
  )
  assert partial.radiant_intensity_W_sr_m == (0.0, 12.0)
  assert partial.validity_mask == (False, True)
####


def test_surface_radiance_requires_source_lineage_and_aligned_geometry() -> None:
  base = {
    'wavelengths_m': (1.0e-6,),
    'surface_element_ids': ('front',),
    'surface_areas_m2': (1.0,),
    'surface_normals': ((1.0, 0.0, 0.0),),
    'spectral_radiance_W_m2_sr_m': ((2.0,),),
    'observer_direction': (1.0, 0.0, 0.0),
    'source_state_fingerprint': 'c' * 64,
    'frame_id': 'source-frame',
    'time_s': 0.0,
  }
  with pytest.raises(ValueError, match='surface_areas_m2 must be finite'):
    integrate_surface_radiance_to_intensity(**{**base, 'surface_areas_m2': ()})
  ####
  with pytest.raises(ValueError, match='lowercase SHA-256'):
    integrate_surface_radiance_to_intensity(
      **{**base, 'source_state_fingerprint': 'source'}
    )
  ####
####


def test_bandpass_detector_integrates_and_can_normalize_response() -> None:
  kwargs = {
    'wavelengths_m': (1.0e-6, 2.0e-6, 3.0e-6),
    'values': ((1.0, 2.0, 3.0),),
    'response_wavelengths_m': (1.0e-6, 2.0e-6, 3.0e-6),
    'response': (0.0, 1.0, 0.0),
    'band_min_m': 1.5e-6,
    'band_max_m': 2.5e-6,
    'response_id': 'synthetic-bandpass-v1',
  }
  integrated = integrate_bandpass_detector_rows(**kwargs)
  normalized = integrate_bandpass_detector_rows(normalized_response=True, **kwargs)

  assert integrated.values == pytest.approx((1.5e-6,))
  assert normalized.values == pytest.approx((2.0,))
  assert integrated.validity_mask == (True,)
  assert normalized.response_integral_m == pytest.approx(0.75e-6)
  assert integrated.operator_id == 'op.sensor.bandpass-detector'
####


def test_bandpass_detector_rejects_response_extrapolation() -> None:
  with pytest.raises(ValueError, match='outside the detector response domain'):
    integrate_bandpass_detector_rows(
      (1.0e-6, 2.0e-6, 3.0e-6),
      ((1.0, 2.0, 3.0),),
      (1.5e-6, 2.5e-6),
      (1.0, 1.0),
      band_min_m=1.0e-6,
      band_max_m=3.0e-6,
    )
  ####
####
