from __future__ import annotations

import pytest

from exhaust_plume.validation.measurement_operators import (
  convert_wavelength_density_rows_to_wavenumber_density,
  convert_wavenumber_density_rows_to_wavelength_density,
  integrate_spectral_band_rows,
  peak_normalize_spectral_rows,
  sample_spectral_rows,
)


def test_sampling_is_linear_and_does_not_extrapolate() -> None:
  result = sample_spectral_rows(
    (1.0e-6, 3.0e-6),
    ((2.0, 6.0),),
    (1.5e-6, 2.5e-6),
  )

  assert result.values == ((3.0, 5.0),)
  assert result.validity_mask == ((True, True),)
  with pytest.raises(ValueError, match='outside the source spectral domain'):
    sample_spectral_rows((1.0e-6, 3.0e-6), ((2.0, 6.0),), (0.5e-6,))
  ####
####


def test_peak_normalization_preserves_invalid_samples_and_records_factor() -> None:
  result = peak_normalize_spectral_rows(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((2.0, 0.0, 4.0), (1.0, 2.0, 3.0)),
    validity_mask=((True, False, True), (False, False, False)),
  )

  assert result.values == ((0.5, 0.0, 1.0), (0.0, 0.0, 0.0))
  assert result.validity_mask == ((True, False, True), (False, False, False))
  assert result.normalization_factors == (4.0, None)
  assert result.peak_indices == (2, None)
####


def test_band_integration_interpolates_endpoints_and_rejects_invalid_spans() -> None:
  result = integrate_spectral_band_rows(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 2.0, 3.0), (1.0, 2.0, 3.0)),
    1.5e-6,
    2.5e-6,
  )

  assert result.values == pytest.approx((2.0e-6, 2.0e-6))
  assert result.validity_mask == (True, True)

  invalid = integrate_spectral_band_rows(
    (1.0e-6, 2.0e-6, 3.0e-6),
    ((1.0, 2.0, 3.0),),
    1.5e-6,
    2.5e-6,
    validity_mask=((True, False, True),),
  )
  assert invalid.values == (0.0,)
  assert invalid.validity_mask == (False,)
####


def test_wavenumber_density_conversion_applies_jacobian_and_reorders_masked_rows() -> None:
  result = convert_wavenumber_density_rows_to_wavelength_density(
    (1000.0, 2000.0, 4000.0),
    ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0)),
    input_units='relative per cm^-1',
    output_units='relative per m',
    validity_mask=((True, True, True), (True, False, True)),
  )

  assert result.source_wavenumbers_cm_inverse == (4000.0, 2000.0, 1000.0)
  assert result.wavelengths_m == pytest.approx((2.5e-6, 5.0e-6, 1.0e-5))
  assert result.jacobian_cm_inverse_per_m == pytest.approx((1.6e9, 4.0e8, 1.0e8))
  assert result.spectral_density_per_m[0] == pytest.approx((4.8e9, 8.0e8, 1.0e8))
  assert result.spectral_density_per_m[1] == pytest.approx((9.6e9, 0.0, 4.0e8))
  assert result.validity_mask == ((True, True, True), (True, False, True))
  assert result.input_units == 'relative per cm^-1'
  assert result.output_units == 'relative per m'
  assert result.operator_id == 'op.sensor.spectral-density-coordinate-transform'

  inverse = convert_wavelength_density_rows_to_wavenumber_density(
    result.wavelengths_m,
    result.spectral_density_per_m,
    input_units='relative per m',
    output_units='relative per cm^-1',
    validity_mask=result.validity_mask,
  )
  assert inverse.wavenumbers_cm_inverse == pytest.approx((1000.0, 2000.0, 4000.0))
  assert inverse.jacobian_m_per_cm_inverse == pytest.approx((1.0e-8, 2.5e-9, 6.25e-10))
  assert inverse.spectral_density_per_cm_inverse[0] == pytest.approx((1.0, 2.0, 3.0))
  assert inverse.spectral_density_per_cm_inverse[1] == pytest.approx((4.0, 0.0, 6.0))
  assert inverse.validity_mask == ((True, True, True), (True, False, True))
####


def test_wavenumber_density_conversion_rejects_invalid_axes_and_units() -> None:
  with pytest.raises(ValueError, match='strictly increasing'):
    convert_wavenumber_density_rows_to_wavelength_density(
      (1000.0, 1000.0),
      ((1.0, 2.0),),
      input_units='relative per cm^-1',
      output_units='relative per m',
    )
  ####
  with pytest.raises(ValueError, match='input_units'):
    convert_wavenumber_density_rows_to_wavelength_density(
      (1000.0, 2000.0),
      ((1.0, 2.0),),
      input_units=' ',
      output_units='relative per m',
    )
  ####
####
