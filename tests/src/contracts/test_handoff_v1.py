from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from exhaust_plume.api import v1
from exhaust_plume.api.contracts import Applicability, FrameRef, PlumeFluxSection, Pose3, Provenance, SpeciesMassFlow
from exhaust_plume.contracts import (
  HandoffApplicabilityV1,
  HandoffFrameV1,
  HandoffPoseV1,
  PlumeFluxSectionV1,
)

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / 'fixtures' / 'contracts' / 'plume_flux_section_v1.json'


def _payload() -> dict[str, object]:
  return json.loads(FIXTURE.read_text(encoding='utf-8'))
####


def _legacy_section() -> PlumeFluxSection:
  return PlumeFluxSection(
    time_s=2.0,
    frame=FrameRef(
      frame_id='plume-local',
      parent_frame_id='world',
      pose_parent_from_frame=Pose3(
        translation_m=(0.0, 0.0, 0.0),
        rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
      ),
    ),
    section_pose=Pose3(
      translation_m=(1.0, 2.0, 3.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    normal=(1.0, 0.0, 0.0),
    area_m2=0.2,
    mass_flow_kgps=1.5,
    momentum_flux_N=(60.0, 0.0, 0.0),
    total_energy_flow_W=800_000.0,
    species_mass_flows_kgps=(SpeciesMassFlow(species_id='exhaust', mass_flow_kgps=1.5),),
    pressure_Pa=101_325.0,
    ambient_pressure_Pa=101_325.0,
    pressure_match_relative_residual=0.0,
    cross_section_second_moment_m2=((0.01, 0.0), (0.0, 0.01)),
    provenance=Provenance(
      model_id='legacy-source',
      model_version='1.0.0',
      code_revision='legacy-revision',
      configuration_sha256='4' * 64,
    ),
    applicability=Applicability(supported=True),
  )
####


def test_v1_section_preserves_explicit_center_and_energy_semantics() -> None:
  section = PlumeFluxSectionV1.model_validate(_payload())

  assert section.center_m == section.section_pose.translation_m
  assert section.solver_handoff_ready is True
  assert section.stagnation_enthalpy_flux_W == 800_000.0
  assert section.total_energy_flow_W is None
  assert sum(item.mass_flow_kg_s for item in section.species_mass_flows_kg_s) == pytest.approx(
    section.mass_flow_kg_s,
  )
####


def test_legacy_energy_measure_is_retained_without_becoming_enthalpy() -> None:
  payload = _payload()
  payload['stagnation_enthalpy_flux_W'] = None
  payload['total_energy_flow_W'] = 810_000.0

  section = PlumeFluxSectionV1.model_validate(payload)

  assert section.solver_handoff_ready is False
  assert section.stagnation_enthalpy_flux_W is None
  assert section.total_energy_flow_W == 810_000.0
####


def test_v1_section_rejects_species_mass_flow_mismatch() -> None:
  payload = _payload()
  payload['species_mass_flows_kg_s'][0]['mass_flow_kg_s'] = 1.4

  with pytest.raises(ValidationError, match='reconcile with total mass flow'):
    PlumeFluxSectionV1.model_validate(payload)
  ####
####


def test_v1_section_rejects_invalid_pressure_thrust_decomposition() -> None:
  payload = _payload()
  payload['pressure_Pa'] = 111_325.0
  payload['pressure_match_relative_residual'] = (111_325.0 - 101_325.0) / 101_325.0

  with pytest.raises(ValidationError, match='pressure_thrust_N does not close'):
    PlumeFluxSectionV1.model_validate(payload)
  ####
####


def test_v1_section_rejects_center_pose_mismatch() -> None:
  payload = _payload()
  payload['center_m'] = (0.1, 0.0, 0.0)

  with pytest.raises(ValidationError, match='center_m must match'):
    PlumeFluxSectionV1.model_validate(payload)
  ####
####


def test_v1_section_rejects_non_positive_semidefinite_moment() -> None:
  payload = _payload()
  payload['cross_section_second_moment_m2'] = ((0.01, 0.02), (0.02, 0.01))

  with pytest.raises(ValidationError, match='positive semidefinite'):
    PlumeFluxSectionV1.model_validate(payload)
  ####
####


def test_v1_numeric_contract_rejects_boolean_values() -> None:
  payload = _payload()
  payload['time_s'] = True
  with pytest.raises(ValidationError, match='numeric values must not be booleans'):
    PlumeFluxSectionV1.model_validate(payload)
  ####

  with pytest.raises(ValidationError, match='pose values must not be booleans'):
    HandoffPoseV1(
      translation_m=(True, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    )
  ####
  with pytest.raises(ValidationError):
    HandoffApplicabilityV1(supported=1, violations=('outside domain',))
  ####

  payload = _payload()
  payload['center_m'] = (True, 0.0, 0.0)
  with pytest.raises(ValidationError, match='numeric values must not be booleans'):
    PlumeFluxSectionV1.model_validate(payload)
  ####
####


def test_legacy_adapter_round_trips_representable_fields_losslessly() -> None:
  legacy = _legacy_section()

  canonical = v1.plume_flux_section_v1_from_legacy(legacy)
  restored = v1.plume_flux_section_v1_to_legacy(canonical)

  assert canonical.stagnation_enthalpy_flux_W is None
  assert canonical.total_energy_flow_W == legacy.total_energy_flow_W
  assert canonical.solver_handoff_ready is False
  assert restored.model_dump(mode='json') == legacy.model_dump(mode='json')
####


def test_legacy_adapter_rejects_canonical_only_enthalpy_instead_of_dropping_it() -> None:
  canonical = PlumeFluxSectionV1.model_validate(_payload())

  with pytest.raises(ValueError, match='cannot preserve stagnation_enthalpy_flux_W'):
    v1.plume_flux_section_v1_to_legacy(canonical)
  ####
####


def test_legacy_adapter_rejects_canonical_producer_metadata_instead_of_dropping_it() -> None:
  payload = _payload()
  payload['stagnation_enthalpy_flux_W'] = None
  payload['total_energy_flow_W'] = 810_000.0
  payload['characteristic_radius_m'] = None
  payload['provenance']['producer_metadata'] = {'gamma': '1.4'}
  canonical = PlumeFluxSectionV1.model_validate(payload)

  with pytest.raises(ValueError, match='cannot preserve provenance producer_metadata'):
    v1.plume_flux_section_v1_to_legacy(canonical)
  ####
####


def test_v1_section_requires_its_pose_axis_to_match_the_positive_normal() -> None:
  payload = _payload()
  payload['normal'] = (0.0, 1.0, 0.0)

  with pytest.raises(ValidationError, match='normal must match the section pose local \\+x axis'):
    PlumeFluxSectionV1.model_validate(payload)
  ####
####


def test_v1_frame_transform_rotates_vectors_and_translates_section_center() -> None:
  section = PlumeFluxSectionV1.model_validate(_payload())
  root_pose = HandoffPoseV1(
    translation_m=(0.0, 0.0, 0.0),
    rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
  )
  target_frame = HandoffFrameV1(
    frame_id='world',
    parent_frame_id=None,
    pose_parent_from_frame=root_pose,
  )
  half_turn = 2.0**-0.5
  target_from_source = HandoffPoseV1(
    translation_m=(1.0, 2.0, 3.0),
    rotation_xyzw=(0.0, 0.0, half_turn, half_turn),
  )

  transformed = v1.transform_plume_flux_section_v1(
    section,
    target_frame=target_frame,
    target_from_source=target_from_source,
  )

  assert transformed.frame.frame_id == 'world'
  assert transformed.center_m == pytest.approx((1.0, 2.0, 3.0))
  assert transformed.normal == pytest.approx((0.0, 1.0, 0.0))
  assert transformed.momentum_flux_N == pytest.approx((0.0, 60.0, 0.0))
  assert transformed.cross_section_second_moment_m2 == section.cross_section_second_moment_m2
####
