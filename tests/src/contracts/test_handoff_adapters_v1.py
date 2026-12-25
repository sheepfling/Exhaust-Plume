from __future__ import annotations

import pytest

from exhaust_plume.api import v1
from exhaust_plume.contracts.handoff import PlumeFluxSection
from exhaust_plume.contracts.handoff_v1 import (
  HandoffApplicabilityV1,
  HandoffFrameV1,
  HandoffPoseV1,
  HandoffProvenanceV1,
)


def _solver_section(*, ambient_pressure_Pa: float | None = 100_000.0) -> PlumeFluxSection:
  return PlumeFluxSection(
    center_plume_m=(1.0, 2.0, 3.0),
    normal_plume=(1.0, 0.0, 0.0),
    area_m2=0.2,
    mass_flow_kg_s=1.5,
    momentum_flux_plume_n=(8_000.0, 0.0, 0.0),
    total_enthalpy_flux_w=800_000.0,
    species_mass_flow_rates_kg_s=(('exhaust', 1.5),),
    pressure_Pa=110_000.0,
    characteristic_radius_m=0.25,
    provider_metadata={'source': 'solver-test', 'gamma': '1.4'},
    ambient_pressure_Pa=ambient_pressure_Pa,
  )
####


def _frame() -> HandoffFrameV1:
  return HandoffFrameV1(
    frame_id='plume-local',
    parent_frame_id='world',
    pose_parent_from_frame=HandoffPoseV1(
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
  )
####


def _section_pose(*, rotation_xyzw: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)) -> HandoffPoseV1:
  return HandoffPoseV1(
    translation_m=(1.0, 2.0, 3.0),
    rotation_xyzw=rotation_xyzw,
  )
####


def _provenance() -> HandoffProvenanceV1:
  return HandoffProvenanceV1(
    model_id='test-solver',
    model_version='1.0.0',
    code_revision='test-revision',
    configuration_sha256='a' * 64,
  )
####


def _adapt(section: PlumeFluxSection, *, section_pose: HandoffPoseV1 | None = None):
  return v1.plume_flux_section_v1_from_solver_state(
    section,
    time_s=2.0,
    frame=_frame(),
    section_pose=section_pose or _section_pose(),
    cross_section_second_moment_m2=((0.01, 0.0), (0.0, 0.01)),
    provenance=_provenance(),
    applicability=HandoffApplicabilityV1(supported=True),
    uncertainty={},
  )
####


def test_solver_handoff_adapter_preserves_conservative_values_and_lineage() -> None:
  adapted = _adapt(_solver_section())

  assert adapted.time_s == 2.0
  assert adapted.frame.frame_id == 'plume-local'
  assert adapted.center_m == (1.0, 2.0, 3.0)
  assert adapted.normal == (1.0, 0.0, 0.0)
  assert adapted.stagnation_enthalpy_flux_W == 800_000.0
  assert adapted.total_energy_flow_W is None
  assert adapted.pressure_thrust_N == pytest.approx((2_000.0, 0.0, 0.0))
  assert adapted.advective_momentum_flux_N == pytest.approx((6_000.0, 0.0, 0.0))
  assert adapted.provenance.producer_metadata == {'source': 'solver-test', 'gamma': '1.4'}
  assert adapted.applicability.supported is True
####


def test_solver_handoff_adapter_requires_ambient_pressure_for_momentum_decomposition() -> None:
  with pytest.raises(ValueError, match='cannot be adapted without ambient pressure'):
    _adapt(_solver_section(ambient_pressure_Pa=None))
  ####
####


def test_solver_handoff_adapter_rejects_a_section_pose_with_wrong_normal() -> None:
  half = 2.0**-0.5
  wrong_pose = _section_pose(rotation_xyzw=(0.0, 0.0, half, half))

  with pytest.raises(ValueError, match='normal must match the section pose local \\+x axis'):
    _adapt(_solver_section(), section_pose=wrong_pose)
  ####
####
