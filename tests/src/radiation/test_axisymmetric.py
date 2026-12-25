from __future__ import annotations

from math import exp, log, sqrt

import pytest

from exhaust_plume.radiation import (
  AXISYMMETRIC_RADIAL_CHORD_OPERATOR_ID,
  ZONE_EMISSIVITY_TO_ABSORPTION_OPERATOR_ID,
  AxisymmetricRadialRadianceProfile,
  absorption_coefficients_from_zone_emissivity,
  integrate_axisymmetric_radial_radiance,
)


def test_transparent_uniform_cylinder_matches_analytic_chord_integral() -> None:
  profile = AxisymmetricRadialRadianceProfile(
    radial_edges_m=(0.0, 2.0),
    wavelengths_m=(1.0e-6,),
    radial_spectral_radiance_per_m=((3.0,),),
    absorption_coefficient_per_m=((0.0,),),
    axial_position_m=0.4,
    frame_id='plume-local',
  )

  result = integrate_axisymmetric_radial_radiance(profile, (0.0, 1.0, 2.0))

  assert result.operator_id == AXISYMMETRIC_RADIAL_CHORD_OPERATOR_ID
  assert result.axial_position_m == 0.4
  assert result.frame_id == 'plume-local'
  assert result.path_length_m == pytest.approx((4.0, 2.0 * sqrt(3.0), 0.0))
  assert tuple(row[0] for row in result.spectral_radiance_w_m2_sr_m) == pytest.approx(
    (12.0, 6.0 * sqrt(3.0), 0.0)
  )
  assert result.background_transmittance == ((1.0,), (1.0,), (1.0,))
  assert result.optical_depth == ((0.0,), (0.0,), (0.0,))
  assert result.validity_mask == ((True,), (True,), (True,))
####


def test_absorbing_uniform_cylinder_matches_homogeneous_transfer() -> None:
  profile = AxisymmetricRadialRadianceProfile(
    radial_edges_m=(0.0, 1.0),
    wavelengths_m=(2.0e-6,),
    radial_spectral_radiance_per_m=((6.0,),),
    absorption_coefficient_per_m=((2.0,),),
    axial_position_m=0.0,
    frame_id='test',
  )

  result = integrate_axisymmetric_radial_radiance(profile, (0.0,))
  expected_transmittance = exp(-4.0)

  assert result.path_length_m == (2.0,)
  assert result.spectral_radiance_w_m2_sr_m[0][0] == pytest.approx(
    3.0 * (1.0 - expected_transmittance)
  )
  assert result.background_transmittance[0][0] == pytest.approx(expected_transmittance)
  assert result.optical_depth[0][0] == pytest.approx(4.0)
####


def test_multishell_transfer_attenuates_far_side_by_near_shells() -> None:
  profile = AxisymmetricRadialRadianceProfile(
    radial_edges_m=(0.0, 1.0, 2.0),
    wavelengths_m=(1.0e-6,),
    radial_spectral_radiance_per_m=((2.0,), (4.0,)),
    absorption_coefficient_per_m=((0.5,), (1.0,)),
    axial_position_m=0.0,
    frame_id='test',
  )

  result = integrate_axisymmetric_radial_radiance(profile, (0.0,))
  inner_transmission = exp(-0.5)
  outer_transmission = exp(-1.0)
  inner_emission = 2.0 / 0.5 * (1.0 - inner_transmission)
  outer_emission = 4.0 / 1.0 * (1.0 - outer_transmission)
  expected = (
    outer_emission
    + outer_transmission * inner_emission
    + outer_transmission * inner_transmission * inner_emission
    + outer_transmission * inner_transmission**2 * outer_emission
  )

  assert result.path_length_m == (4.0,)
  assert result.spectral_radiance_w_m2_sr_m[0][0] == pytest.approx(expected)
  assert result.background_transmittance[0][0] == pytest.approx(
    outer_transmission**2 * inner_transmission**2
  )
  assert result.optical_depth[0][0] == pytest.approx(3.0)
####


def test_chord_mask_only_invalidates_wavelengths_that_cross_missing_shells() -> None:
  profile = AxisymmetricRadialRadianceProfile(
    radial_edges_m=(0.0, 1.0, 2.0),
    wavelengths_m=(1.0e-6, 2.0e-6),
    radial_spectral_radiance_per_m=((1.0, 2.0), (3.0, 4.0)),
    absorption_coefficient_per_m=((0.0, 0.0), (0.0, 0.0)),
    validity_mask=((False, True), (True, True)),
    axial_position_m=0.0,
    frame_id='test',
  )

  result = integrate_axisymmetric_radial_radiance(profile, (0.0, 1.5))

  assert result.validity_mask == ((False, True), (True, True))
  assert result.spectral_radiance_w_m2_sr_m[0] == (0.0, 12.0)
  assert result.spectral_radiance_w_m2_sr_m[1] == pytest.approx(
    (6.0 * sqrt(1.75), 8.0 * sqrt(1.75))
  )
  assert result.background_transmittance[0] == (1.0, 1.0)
####


def test_invalid_chord_geometry_and_profile_shapes_are_rejected() -> None:
  profile = AxisymmetricRadialRadianceProfile(
    radial_edges_m=(0.0, 1.0),
    wavelengths_m=(1.0e-6,),
    radial_spectral_radiance_per_m=((1.0,),),
    absorption_coefficient_per_m=((0.0,),),
    axial_position_m=0.0,
    frame_id='test',
  )
  with pytest.raises(ValueError, match='within the radial profile extent'):
    integrate_axisymmetric_radial_radiance(profile, (1.1,))
  ####
  with pytest.raises(ValueError, match='start at zero'):
    AxisymmetricRadialRadianceProfile(
      radial_edges_m=(0.1, 1.0),
      wavelengths_m=(1.0e-6,),
      radial_spectral_radiance_per_m=((1.0,),),
      absorption_coefficient_per_m=((0.0,),),
      axial_position_m=0.0,
      frame_id='test',
    )
  ####
  with pytest.raises(ValueError, match='shape'):
    AxisymmetricRadialRadianceProfile(
      radial_edges_m=(0.0, 1.0, 2.0),
      wavelengths_m=(1.0e-6,),
      radial_spectral_radiance_per_m=((1.0,),),
      absorption_coefficient_per_m=((0.0,), (0.0,)),
      axial_position_m=0.0,
      frame_id='test',
    )
  ####
####


def test_zone_emissivity_converts_to_absorption_without_clipping() -> None:
  absorption = absorption_coefficients_from_zone_emissivity(
    (0.01, 0.02),
    ((0.0, 0.5), (0.75, 0.9)),
  )

  assert absorption.absorption_coefficient_per_m[0] == pytest.approx(
    (0.0, -log(0.5) / 0.01)
  )
  assert absorption.absorption_coefficient_per_m[1] == pytest.approx(
    (-log(0.25) / 0.02, -log(0.1) / 0.02)
  )
  assert absorption.validity_mask == ((True, True), (True, True))
  assert absorption.operator_id == ZONE_EMISSIVITY_TO_ABSORPTION_OPERATOR_ID
  partial = absorption_coefficients_from_zone_emissivity(
    (0.01,),
    ((0.5, 1.0),),
    validity_mask=((True, False),),
  )
  assert partial.absorption_coefficient_per_m[0] == pytest.approx(
    (-log(0.5) / 0.01, 0.0)
  )
  assert partial.validity_mask == ((True, False),)
  with pytest.raises(ValueError, match=r'\[0, 1\)'):
    absorption_coefficients_from_zone_emissivity((0.01,), ((1.0,),))
  ####
  with pytest.raises(ValueError, match='one non-empty row per zone width'):
    absorption_coefficients_from_zone_emissivity((0.01, 0.02), ((0.5,),))
  ####
####
