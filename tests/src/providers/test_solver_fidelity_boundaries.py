from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from exhaust_plume.providers import (
  GrayRayTransferProvider,
  PlanarMocGrayRayTransferProvider,
  ShockCellVisualProvider,
  SignatureTableProvider,
  StraightAnalyticalProvider,
)

ROOT = Path(__file__).resolve().parents[3]
MATRIX_PATH = ROOT / 'docs' / 'solver_fidelity_matrix_v1.json'


def _matrix() -> dict[str, Any]:
  return json.loads(MATRIX_PATH.read_text(encoding='utf-8'))
####


def test_matrix_distinguishes_product_targets_from_optical_intermediate() -> None:
  from scripts.validate_lane_releases import REQUIRED_PRODUCT_ACCEPTANCE_IDS

  matrix = _matrix()
  assert matrix['product_capabilities'] == REQUIRED_PRODUCT_ACCEPTANCE_IDS
  direct = set(matrix['products'])
  targets = set(matrix['product_capabilities'].values())
  assert targets - direct == {'plume.image.spectral-radiance@1'}
  assert direct - targets == {'plume.optical.spectral-ray-transfer@1'}
####


def _active_descriptors() -> dict[str, Any]:
  providers = (
    GrayRayTransferProvider(),
    ShockCellVisualProvider(),
    StraightAnalyticalProvider(),
    SignatureTableProvider(),
  )
  return {provider.descriptor.provider_id: provider.descriptor for provider in providers}
####


def test_fidelity_matrix_has_separate_active_and_downstream_lanes() -> None:
  matrix = _matrix()
  assert matrix['matrix_id'] == 'solver-fidelity-matrix-v1'
  lanes = {lane['lane_id']: lane for lane in matrix['lanes']}
  assert lanes['planar-moc-primitives-v1']['status'] == 'experimental'
  assert lanes['planar-moc-primitives-v1']['provider_ids'] == ['plume.visual.planar-moc']
  assert lanes['shock-cell-basic-v1']['status'] == 'experimental'
  assert lanes['shock-cell-reduced-order-v1']['status'] == 'experimental'
  assert lanes['shock-cell-reduced-order-v1']['provider_ids'] == ['plume.shock-train-reduced-order']
  assert lanes['shock-cell-reduced-order-v1']['focal_plane_array'] == 'not_supported'
  assert lanes['signature-table-mvp-v1']['status'] == 'active'
  assert lanes['washed-integral-v1']['status'] == 'active-validation-pending'
  assert lanes['washed-integral-v1']['provider_ids'] == ['plume.visual.curved-integral']
  assert lanes['washed-integral-v1']['advertised_capabilities'] == ['plume.visual.sectioned-tube@1']
  assert lanes['optical-transfer-v1']['status'] == 'active'
  assert lanes['focal-plane-array-v1']['status'] == 'validated-downstream'
  assert lanes['shock-cell-basic-v1']['focal_plane_array'] == 'not_supported'
####


def test_axisymmetric_moc_research_lane_is_separate_and_nonpromotable() -> None:
  matrix = _matrix()
  research_lanes = {
    lane['lane_id']: lane
    for lane in matrix['research_solver_lanes']
  }
  axisymmetric = research_lanes['axisymmetric-moc-research-v1']

  assert axisymmetric['geometry'] == 'axisymmetric-meridional'
  assert axisymmetric['product_capabilities'] == []
  assert axisymmetric['production_claim_allowed'] is False
  assert axisymmetric['physical_source_admission_allowed'] is False
  assert 'subsonic radial stations' in axisymmetric['unsupported_inputs']
  assert 'radially varying total temperature' in axisymmetric['unsupported_inputs']
  assert axisymmetric['validation_status'].startswith('local-equation-and-contract-tests-only')
####


def test_planar_moc_gray_transfer_is_a_separate_experimental_lane() -> None:
  lane = next(
    lane for lane in _matrix()['lanes']
    if lane['lane_id'] == 'planar-moc-gray-transfer-v1'
  )
  descriptor = PlanarMocGrayRayTransferProvider().descriptor

  assert lane['status'] == 'experimental'
  assert lane['provider_ids'] == ['plume.planar-moc-gray-ray-transfer']
  assert lane['advertised_capabilities'] == ['plume.optical.spectral-ray-transfer@1']
  assert set(lane['advertised_capabilities']).isdisjoint(lane['forbidden_capabilities'])
  assert {capability.wire_id for capability in descriptor.supported_capabilities} == {
    'plume.optical.spectral-ray-transfer@1'
  }
  assert 'fidelity profile: planar-moc-gray-transfer-v1' in descriptor.notes
  assert 'research-only' in lane['claim_ceiling'].lower()
####


def test_active_provider_capabilities_match_their_fidelity_lane() -> None:
  lanes = {
    lane['lane_id']: lane
    for lane in _matrix()['lanes']
    if lane['status'] == 'active'
  }
  descriptors = _active_descriptors()
  for lane in lanes.values():
    advertised = set(lane['advertised_capabilities'])
    forbidden = set(lane['forbidden_capabilities'])
    assert advertised.isdisjoint(forbidden)
    for provider_id in lane['provider_ids']:
      descriptor = descriptors[provider_id]
      actual = {capability.wire_id for capability in descriptor.supported_capabilities}
      assert actual == advertised
      assert actual.isdisjoint(forbidden)
      assert f"fidelity profile: {lane['lane_id']}" in descriptor.notes
    ####
  ####
####


def test_model_signature_compositions_are_explicit_and_non_promotable() -> None:
  matrix = _matrix()
  lanes = {
    lane['lane_id']: lane
    for lane in matrix['lanes']
  }
  basic = lanes['shock-cell-basic-v1']
  forbidden = set(basic['forbidden_capabilities'])
  assert basic['advertised_capabilities'] == ['plume.visual.sectioned-tube@1']
  assert 'plume.signature.spectral-radiant-intensity@1' in forbidden
  assert 'plume.optical.spectral-ray-transfer@1' in forbidden
  assert 'plume.image.spectral-radiance@1' in forbidden
  assert 'quick-look only' in basic['claim_ceiling'].lower()
  assert 'not a mainline or production decision source' in basic['claim_ceiling'].lower()
  assert basic['complexity_policy'].startswith('frozen-ceiling')

  compositions = matrix['downstream_signature_compositions']
  source_lanes = {
    lane_id
    for composition in compositions
    for lane_id in composition['source_model_lanes']
  }
  assert source_lanes == {
    'shock-cell-basic-v1',
    'shock-cell-reduced-order-v1',
    'straight-integral-v1',
    'washed-integral-v1',
    'planar-moc-primitives-v1',
  }
  for composition in compositions:
    assert composition['output_capability'] == (
      'plume.signature.spectral-radiant-intensity@1'
    )
    assert composition['production_claim_allowed'] is False
    assert composition['fpa_source_eligible'] is False
  ####
####


def test_basic_lane_explicitly_blocks_resolved_ray_and_fpa_promotion() -> None:
  basic = next(
    lane for lane in _matrix()['lanes']
    if lane['lane_id'] == 'shock-cell-basic-v1'
  )
  forbidden = set(basic['forbidden_capabilities'])
  assert 'plume.optical.spectral-ray-transfer@1' in forbidden
  assert 'plume.image.spectral-radiance@1' in forbidden
  complexity_policy = basic['complexity_policy']
  assert 'opt-in exploratory non-mainline lane;' in complexity_policy
  assert 'production claims blocked' in complexity_policy
  assert 'higher fidelity requires a new lane' in complexity_policy
####


def test_fpa_lane_requires_ray_transfer_and_detector_contracts() -> None:
  fpa = next(
    lane for lane in _matrix()['lanes']
    if lane['lane_id'] == 'focal-plane-array-v1'
  )
  assert fpa['provider_ids'] == []
  assert 'plume.optical.spectral-ray-transfer@1' in fpa['requires']
  assert 'detector-response-contract' in fpa['requires']
  assert fpa['focal_plane_array'] == 'downstream-adapter'
####
