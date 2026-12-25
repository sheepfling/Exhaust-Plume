from __future__ import annotations

from math import cos, exp, pi, sin, sqrt

import pytest

from exhaust_plume import Pose, SPECTRAL_RAY_TRANSFER_V1, SpectralRayTransferRequest
from exhaust_plume.contracts.errors import ProviderConfigurationError
from exhaust_plume.geometry import SectionedTubeSupport
from exhaust_plume.providers import CurvedGrayRayTransferProvider, GrayRayTransferDefinition


def _definition(*, allow: bool = True) -> GrayRayTransferDefinition:
  return GrayRayTransferDefinition(
    frame_id='sensor',
    support=SectionedTubeSupport(
      frame_id='sensor',
      centers_m=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0)),
      radii_m=(0.3, 0.3, 0.3),
    ),
    wavelengths_m=(1.0e-6, 2.0e-6),
    source_function_w_sr_m=(2.0, 4.0),
    absorption_coefficient_per_m=(1.0, 2.0),
    allow_curved_support=allow,
  )
####


def test_curved_provider_transfers_through_curved_support() -> None:
  session = CurvedGrayRayTransferProvider().create_session(definition=_definition())
  snapshot = session.create_snapshot(
    time_s=0.0,
    source_pose=Pose(frame_id='world', translation_m=(0.0, 0.0, 0.0), rotation_xyzw=(0.0, 0.0, 0.0, 1.0)),
    dynamic_state={},
    ambient_state={},
  )
  result = snapshot.evaluate(
    SPECTRAL_RAY_TRANSFER_V1,
    SpectralRayTransferRequest(
      ray_frame_id='sensor',
      ray_origins_m=((-1.0, 0.0, 0.0),),
      ray_directions=((1.0, 0.0, 0.0),),
      ray_t_min_m=(0.0,),
      ray_t_max_m=(5.0,),
      wavelengths_m=(1.0e-6, 2.0e-6),
    ),
  )
  assert result.hit_mask == (True,)
  assert result.metadata.provenance.provider_id == 'plume.curved-gray-ray-transfer'
  assert result.metadata.provenance.metadata['support_geometry'].startswith('curved')
  assert result.metadata.claims.radiation.value == 'gray_approximate'
####


def test_curved_provider_requires_explicit_definition_opt_in() -> None:
  with pytest.raises(ProviderConfigurationError, match='allow curved'):
    CurvedGrayRayTransferProvider().create_session(definition=_definition(allow=False))
  ####
####


def test_curved_gray_transfer_converges_to_analytic_swept_arc_result() -> None:
  curve_radius_m = 5.0
  support_radius_m = 0.4
  ray_offset_m = 2.5
  wavelengths_m = (1.0e-6, 2.0e-6, 3.0e-6)
  source_function = (2.0, 4.0, 6.0)
  absorption = (0.5, 1.0, 1.5)
  reference_path_length_m = (
    sqrt((curve_radius_m + support_radius_m) ** 2 - ray_offset_m**2)
    - sqrt((curve_radius_m - support_radius_m) ** 2 - ray_offset_m**2)
  )
  reference_transmittance = tuple(
    exp(-coefficient * reference_path_length_m)
    for coefficient in absorption
  )
  reference_radiance = tuple(
    source * (1.0 - transmittance)
    for source, transmittance in zip(source_function, reference_transmittance)
  )
  pose = Pose(
    frame_id='world',
    translation_m=(0.0, 0.0, 0.0),
    rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
  )
  transmittance_errors = []
  radiance_errors = []

  for section_count in (3, 5, 9, 17, 33, 65):
    centers = tuple(
      (
        curve_radius_m * cos(index * pi / (2.0 * (section_count - 1))),
        curve_radius_m * sin(index * pi / (2.0 * (section_count - 1))),
        0.0,
      )
      for index in range(section_count)
    )
    support = SectionedTubeSupport(
      frame_id='sensor',
      centers_m=centers,
      radii_m=(support_radius_m,) * section_count,
    )
    definition = GrayRayTransferDefinition(
      frame_id='sensor',
      support=support,
      wavelengths_m=wavelengths_m,
      source_function_w_sr_m=source_function,
      absorption_coefficient_per_m=absorption,
      allow_curved_support=True,
    )
    session = CurvedGrayRayTransferProvider().create_session(
      definition=definition,
    )
    try:
      snapshot = session.create_snapshot(
        time_s=0.0,
        source_pose=pose,
        dynamic_state={},
        ambient_state={},
      )
      result = snapshot.evaluate(
        SPECTRAL_RAY_TRANSFER_V1,
        SpectralRayTransferRequest(
          ray_frame_id='sensor',
          ray_origins_m=((-1.0, ray_offset_m, 0.0),),
          ray_directions=((1.0, 0.0, 0.0),),
          ray_t_min_m=(0.0,),
          ray_t_max_m=(12.0,),
          wavelengths_m=wavelengths_m,
        ),
      )
    finally:
      session.close()
    ####
    assert result.hit_mask == (True,)
    transmittance_errors.append(
      max(
        abs(actual - expected)
        for actual, expected in zip(
          result.background_transmittance[0],
          reference_transmittance,
        )
      )
    )
    radiance_errors.append(
      max(
        abs(actual - expected)
        for actual, expected in zip(
          result.source_spectral_radiance[0],
          reference_radiance,
        )
      )
    )
  ####

  assert all(
    refined < previous
    for previous, refined in zip(
      transmittance_errors,
      transmittance_errors[1:],
    )
  )
  assert all(
    refined < previous
    for previous, refined in zip(radiance_errors, radiance_errors[1:])
  )
  assert transmittance_errors[-1] < 2.0e-5
  assert radiance_errors[-1] < 1.0e-4
####
