from dataclasses import replace

import pytest

from exhaust_plume.models.moc.coupled_euler_free_boundary import (
  MocReflectedDomainCoupledEulerOutletBoundaryMode,
)
from exhaust_plume.validation.moc_coupled_euler_pressure_outlet_face_audit import (
  MocCoupledEulerCharacteristicOutletFaceAudit,
)


def _audit() -> MocCoupledEulerCharacteristicOutletFaceAudit:
  return MocCoupledEulerCharacteristicOutletFaceAudit(
    source_closure_fingerprint='a' * 64,
    field_fingerprint='b' * 64,
    outlet_boundary_mode=(
      MocReflectedDomainCoupledEulerOutletBoundaryMode
      .CHARACTERISTIC_PRESSURE_RESEARCH.value
    ),
    pressure_target_Pa=100_000.0,
    gamma=1.4,
    terminal_cell_indices=(2, 5),
    outlet_regime_by_face=(
      'subsonic-outflow-characteristic-pressure',
      'subsonic-outflow-characteristic-pressure',
    ),
    outlet_target_consumed_by_face=(True, True),
    face_normals=((1.0, 0.0), (1.0, 0.0)),
    interior_normal_velocity_m_s=(250.0, 280.0),
    interior_sound_speed_m_s=(400.0, 420.0),
    interior_static_pressure_Pa=(95_000.0, 97_000.0),
    ghost_normal_velocity_m_s=(230.0, 260.0),
    ghost_sound_speed_m_s=(380.0, 400.0),
    ghost_static_pressure_Pa=(100_000.0, 100_000.0),
    pressure_residual_Pa=(0.0, 0.0),
    pressure_relative_residual=(0.0, 0.0),
    entropy_log_residual=(0.0, 0.0),
    outgoing_invariant_residual_m_s=(0.0, 0.0),
    tangential_velocity_residual_m_s=(0.0, 0.0),
  )
####


def test_outlet_face_audit_verifies_every_pressure_target_and_invariant():
  audit = _audit()
  assert audit.outlet_target_consumed_by_face == (True, True)
  assert audit.outlet_target_consumed
  assert audit.boundary_condition_verified
  assert audit.as_report()['schema'] == (
    'plume.moc-coupled-euler-characteristic-outlet-face-audit@1'
  )
  assert audit.as_report()['production_claim_allowed'] is False
####


def test_outlet_face_audit_rejects_pressure_residual_not_replayed_from_ghost():
  with pytest.raises(ValueError, match='pressure_residual_Pa must replay'):
    replace(_audit(), pressure_residual_Pa=(1.0, 0.0))
  ####
####


def test_outlet_face_audit_tracks_supersonic_extrapolation_per_face():
  audit = replace(
    _audit(),
    outlet_regime_by_face=(
      'subsonic-outflow-characteristic-pressure',
      'supersonic-outflow-extrapolated',
    ),
    outlet_target_consumed_by_face=(True, False),
    interior_normal_velocity_m_s=(250.0, 500.0),
    interior_sound_speed_m_s=(400.0, 420.0),
    ghost_normal_velocity_m_s=(230.0, 500.0),
    ghost_sound_speed_m_s=(380.0, 420.0),
    ghost_static_pressure_Pa=(100_000.0, 97_000.0),
    pressure_residual_Pa=(0.0, None),
    pressure_relative_residual=(0.0, None),
  )
  assert audit.outlet_target_consumed_by_face == (True, False)
  assert not audit.outlet_target_consumed
  assert audit.boundary_condition_verified
  assert audit.as_report()['outlet_regime_by_face'] == (
    'subsonic-outflow-characteristic-pressure',
    'supersonic-outflow-extrapolated',
  )
####


def test_outlet_face_audit_cannot_promote_global_closure():
  with pytest.raises(ValueError, match='cannot promote the global field'):
    replace(_audit(), global_coupling_verified=True)
  ####
####
