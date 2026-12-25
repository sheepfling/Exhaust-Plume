from __future__ import annotations

import csv
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc import (
  MocAxisymmetricRotationalFieldResult,
  build_axisymmetric_nozzle_startline,
  march_axisymmetric_nozzle_startline,
)
from exhaust_plume.models.nozzle import NozzleExitProfile, NozzleExitProfileStation
from exhaust_plume.products import (
  MOC_AXISYMMETRIC_GALLERY_SCHEMA,
  MOC_AXISYMMETRIC_VISUALIZATION_SCHEMA,
  render_axisymmetric_rotational_field_gallery,
  visualize_axisymmetric_rotational_field,
)


def _field() -> MocAxisymmetricRotationalFieldResult:
  gas = CaloricallyPerfectGas.dry_air()
  radii_m = (0.0, 0.025, 0.05, 0.075, 0.1)
  pressures_Pa = (100_000.0, 90_000.0, 80_000.0, 70_000.0, 60_000.0)
  profile = NozzleExitProfile(
    profile_id='axisymmetric-visualization-test-profile',
    source_reference='synthetic test fixture',
    source_sha256='a' * 64,
    exit_radius_m=0.1,
    stations=tuple(
      NozzleExitProfileStation(
        radius_m=radius,
        mach=2.0,
        flow_angle_rad=0.01 * index,
        static_pressure_Pa=pressure,
        static_temperature_K=500.0,
        gas=gas,
      )
      for index, (radius, pressure) in enumerate(zip(radii_m, pressures_Pa, strict=True))
    ),
  )
  startline = build_axisymmetric_nozzle_startline(profile, x_m=0.25)
  assert startline.converged
  result = march_axisymmetric_nozzle_startline(startline, maximum_layers=3)
  assert result.converged
  assert len(result.nodes) == 6
  assert len(result.cells) == 6
  return result
####


def test_axisymmetric_visualization_preserves_exact_xr_nodes_and_open_claims() -> None:
  result = _field()

  view = visualize_axisymmetric_rotational_field(result, frame_id='engine-meridional')

  assert view.schema == MOC_AXISYMMETRIC_VISUALIZATION_SCHEMA
  assert view.frame_id == 'engine-meridional'
  assert view.source_status == result.status.value
  assert view.profile_id == result.profile_id
  assert view.profile_digest_sha256 == result.profile_digest_sha256
  assert len(view.fronts) == len(result.fronts)
  assert len(view.nodes) == len(result.nodes)
  assert len(view.cells) == len(result.cells)
  for visual, source in zip(view.nodes, result.nodes, strict=True):
    assert visual.x_m == source.state.x_m
    assert visual.radius_m == source.state.radius_m
    assert visual.mach == source.state.mach
    assert visual.entropy_over_R == source.state.entropy_over_R
    assert visual.compatibility_residual_plus == source.point_result.compatibility_residual_plus
  ####
  for visual, source in zip(view.cells, result.cells, strict=True):
    assert visual.polygon_xr_m == source.vertices_xr_m
    assert visual.cell_kind == source.cell_kind
    assert visual.model_dump()['cell_values_available'] is False
  ####
  assert view.axis_state is not None
  assert view.axis_state['mach'] == result.centerline_state.mach
  assert view.diagnostics['axis_state_is_boundary_data_not_a_solved_node'] is True
  assert all(node.radius_m > 0.0 for node in view.nodes)
  assert view.physical_closure_verified is False
  assert view.production_claim_allowed is False
  assert len(view.source_result_digest_sha256) == 64
  assert len(view.digest_sha256()) == 64
  with pytest.raises(ValueError, match='source result payload'):
    replace(view, source_result_digest_sha256='0' * 64)
  ####
####


def test_axisymmetric_visualization_rejects_invalid_inputs_and_frames() -> None:
  with pytest.raises(TypeError, match='MocAxisymmetricRotationalFieldResult'):
    visualize_axisymmetric_rotational_field(object())  # type: ignore[arg-type]
  ####
  with pytest.raises(ValueError, match='frame_id'):
    visualize_axisymmetric_rotational_field(_field(), frame_id=' ')
  ####
####


def test_axisymmetric_visualization_rejects_detached_view_values() -> None:
  view = visualize_axisymmetric_rotational_field(_field())

  changed_node = replace(view.nodes[0], mach=view.nodes[0].mach + 0.1)
  with pytest.raises(ValueError, match='visual node does not match'):
    replace(view, nodes=(changed_node, *view.nodes[1:]))
  ####

  with pytest.raises(ValueError, match='profile_id does not match'):
    replace(view, profile_id='different-profile')
  ####
####


def test_axisymmetric_gallery_is_offline_lineage_bound_and_hashed(tmp_path: Path) -> None:
  result = _field()
  manifest = render_axisymmetric_rotational_field_gallery(
    result,
    tmp_path,
    frame_id='engine-meridional',
  )

  assert manifest.schema == MOC_AXISYMMETRIC_GALLERY_SCHEMA
  assert manifest.frame_id == 'engine-meridional'
  assert manifest.physical_closure_verified is False
  assert manifest.production_claim_allowed is False
  assert {item.name for item in manifest.artifacts} == {
    'axisymmetric-rotational-field.json',
    'axisymmetric-rotational-field-nodes.csv',
    'axisymmetric-rotational-field.html',
  }
  for artifact in manifest.artifacts:
    payload = (tmp_path / artifact.name).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == artifact.digest_sha256
    assert len(payload) == artifact.size_bytes
  ####

  payload = json.loads((tmp_path / 'axisymmetric-rotational-field.json').read_text())
  assert payload['source_result_digest_sha256'] == manifest.source_result_digest_sha256
  assert payload['nodes'][0]['radius_m'] == result.nodes[0].state.radius_m
  with (tmp_path / 'axisymmetric-rotational-field-nodes.csv').open(newline='') as source:
    rows = tuple(csv.DictReader(source))
  ####
  assert len(rows) == len(result.nodes)
  assert float(rows[0]['mach']) == result.nodes[0].state.mach
  page = (tmp_path / 'axisymmetric-rotational-field.html').read_text()
  assert 'x–r field' in page
  assert 'exact node samples' in page
  assert 'not revolved into a 3-D plume' in page
  assert 'cell_values_available' in page
####
