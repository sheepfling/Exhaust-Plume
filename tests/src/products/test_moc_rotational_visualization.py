from __future__ import annotations

import csv
from dataclasses import replace
import hashlib
import json
from math import cos, sin
from pathlib import Path

import pytest

from exhaust_plume.models.moc import (
  assemble_source_bound_rotational_shock_ambient_strip,
  fit_attached_shock_boundary,
  solve_attached_compression_to_turn,
)
from exhaust_plume.models.moc.ambient_shock_strip import (
  march_post_shock_ambient_boundary,
)
from exhaust_plume.models.moc.primitives import CharacteristicState
from exhaust_plume.models.moc.rotational_source_strip import (
  MocRotationalSourceStripResult,
)
from exhaust_plume.products import (
  MOC_ROTATIONAL_GALLERY_SCHEMA,
  MOC_ROTATIONAL_VISUALIZATION_SCHEMA,
  render_moc_rotational_source_strip_gallery,
  visualize_moc_rotational_source_strip,
)


def _source_strip(sample_count: int = 9) -> MocRotationalSourceStripResult:
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0,
    gamma=1.4,
    upstream_pressure_Pa=100000.0,
    target_turn_rad=0.2,
  )
  assert compression.beta_rad is not None
  shock_angle = 0.2 - compression.beta_rad
  step = 0.5 / ((sample_count - 1) * abs(sin(shock_angle)))
  points = tuple(
    (
      0.5 + index * step * cos(shock_angle),
      0.5 + index * step * sin(shock_angle),
    )
    for index in range(sample_count)
  )
  upstream_states = tuple(
    CharacteristicState(x_m, y_m, 0.2, 2.0, 1.4)
    for x_m, y_m in points
  )
  shock_fit = fit_attached_shock_boundary(
    upstream_states,
    (100000.0,) * sample_count,
    points,
    (0.0,) * sample_count,
    allow_negative_turn=True,
  )
  assert shock_fit.converged, shock_fit.message
  first = shock_fit.boundary_states[0]
  pressure_factor = (
    1.0 + 0.5 * (first.state.gamma - 1.0) * first.state.mach**2
  ) ** (first.state.gamma / (first.state.gamma - 1.0))
  ambient_pressure = first.downstream_total_pressure_Pa / pressure_factor
  ambient_march = march_post_shock_ambient_boundary(shock_fit, ambient_pressure)
  assert ambient_march.converged, ambient_march.message
  return assemble_source_bound_rotational_shock_ambient_strip(
    shock_fit,
    ambient_march,
  )
####


def test_rotational_field_view_preserves_exact_nodes_and_open_source_lineage() -> None:
  result = _source_strip(9)
  view = visualize_moc_rotational_source_strip(result, frame_id='plume-meridional')

  assert view.schema == MOC_ROTATIONAL_VISUALIZATION_SCHEMA
  assert view.frame_id == 'plume-meridional'
  assert view.source_status == result.status.value
  assert view.field_status == result.field.status.value
  assert len(view.nodes) == len(result.field.nodes) == 8
  assert len(view.cells) == len(result.field.cells) == 7
  assert len(view.interpolation_lineage) == len(result.interpolation_lineage) == 8
  assert len(view.paths) == 3
  assert view.paths[0].path_id == 'shock-front'
  assert view.paths[1].path_id == 'ambient-companion-front'
  assert view.cells[0].node_indices == (0, 1)
  assert view.nodes[0].mach == result.field.nodes[0].state.mach
  assert view.nodes[0].entropy_over_R == result.field.nodes[0].state.entropy_over_R
  assert view.interpolation_lineage[0]['ambient_lower_sample_index'] == (
    result.interpolation_lineage[0].ambient_lower_sample_index
  )
  assert view.diagnostics['physical_closure_verified'] is False
  assert view.diagnostics['chain_promotion_blocked'] is True
  assert view.diagnostics['production_claim_allowed'] is False
  assert view.production_claim_allowed is False
  assert view.physical_closure_verified is False
  assert len(view.source_result_digest_sha256) == 64
  assert len(view.digest_sha256()) == 64
  assert all('cell_values_available' in cell.model_dump() for cell in view.cells)
  with pytest.raises(ValueError, match='source result report'):
    replace(view, source_result_digest_sha256='0' * 64)
  ####
####


def test_rotational_visualization_rejects_wrong_input_and_empty_frame() -> None:
  with pytest.raises(TypeError, match='MocRotationalSourceStripResult'):
    visualize_moc_rotational_source_strip(object())  # type: ignore[arg-type]
  ####
  with pytest.raises(ValueError, match='frame_id'):
    visualize_moc_rotational_source_strip(_source_strip(), frame_id=' ')
  ####
####


def test_rotational_gallery_is_offline_source_bound_and_hashes_artifacts(
  tmp_path: Path,
) -> None:
  result = _source_strip(9)
  manifest = render_moc_rotational_source_strip_gallery(
    result,
    tmp_path,
    frame_id='plume-meridional',
  )

  assert manifest.schema == MOC_ROTATIONAL_GALLERY_SCHEMA
  assert manifest.frame_id == 'plume-meridional'
  assert manifest.source_result_digest_sha256 == (
    visualize_moc_rotational_source_strip(result, frame_id='plume-meridional')
    .source_result_digest_sha256
  )
  assert manifest.physical_closure_verified is False
  assert manifest.production_claim_allowed is False
  with pytest.raises(ValueError, match='cannot claim closure or production'):
    replace(manifest, production_claim_allowed=True)
  ####
  assert {artifact.name for artifact in manifest.artifacts} == {
    'rotational-source-strip.json',
    'rotational-source-strip-nodes.csv',
    'rotational-source-strip.html',
  }
  for artifact in manifest.artifacts:
    payload = (tmp_path / artifact.name).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == artifact.digest_sha256
    assert len(payload) == artifact.size_bytes
  ####

  data = json.loads((tmp_path / 'rotational-source-strip.json').read_text())
  assert data['source_result_digest_sha256'] == manifest.source_result_digest_sha256
  assert data['physical_closure_verified'] is False
  assert data['nodes'][0]['node_index'] == 0
  with (tmp_path / 'rotational-source-strip-nodes.csv').open(newline='') as stream:
    rows = tuple(csv.DictReader(stream))
  ####
  assert len(rows) == len(result.field.nodes)
  assert float(rows[0]['mach']) == result.field.nodes[0].state.mach

  page = (tmp_path / 'rotational-source-strip.html').read_text()
  assert 'x–y field' in page
  assert 'axial sample trace' in page
  assert 'Research only' in page
  assert 'cell-center values' in page
  assert 'Source interpolation brackets' in page
  assert 'https://' not in page
  assert 'source digest' in page
####
