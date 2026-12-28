"""User-facing MVP workflows for lookup-backed spectral signatures."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

from exhaust_plume.api.v1 import (
  Pose,
  ProviderConfigurationError,
  SpectralSignatureRequest,
  SpectralSignatureResult,
  SPECTRAL_RADIANT_INTENSITY_V1,
  canonical_digest,
)
from exhaust_plume.providers.signature_table import (
  SignatureTableConfiguration,
  SignatureTableDefinition,
  SignatureTableProvider,
)
from exhaust_plume.products.signature_timeline import (
  SignatureAngularBinning,
  SignatureAngularHeatmap,
  SignatureTimeline,
  SignatureTimelineSample,
  build_signature_angular_heatmap,
  build_signature_direction_series,
  direction_to_azimuth_elevation,
)
from exhaust_plume.products.workflow_gallery import GalleryArtifact

if TYPE_CHECKING:
  from exhaust_plume.products.mission_timeline import (
    MissionSignatureEvaluator,
    MissionState,
  )
####

__all__ = (
  'evaluate_signature_table_asset',
  'load_signature_table_asset',
  'load_spectral_signature_request',
  'render_signature_plots',
  'render_mission_signature_timeline_gallery',
  'render_signature_timeline_gallery',
  'SIGNATURE_TIMELINE_GALLERY_SCHEMA',
  'SignatureTimelineGalleryManifest',
  'write_signature_result_csv',
  'write_signature_result_json',
  'write_signature_table_asset',
)

_SIGNATURE_ASSET_SCHEMA = 'plume.signature.table-asset@1'
_SIGNATURE_REQUEST_SCHEMA = 'plume.signature.request@1'
SIGNATURE_TIMELINE_GALLERY_SCHEMA = 'plume.signature.angular-timeline-gallery@1'


@dataclass(frozen=True, slots=True)
class SignatureTimelineGalleryManifest:
  """Source-bound artifacts for an exact Signature time-series gallery."""

  schema: str
  product: str
  direction_frame_id: str
  wavelength_index: int
  wavelength_m: float
  times_s: tuple[float, ...]
  source_result_ids: tuple[str, ...]
  selected_direction_indices: tuple[int, ...]
  binning: SignatureAngularBinning
  artifacts: tuple[GalleryArtifact, ...]
  guardrails: tuple[str, ...]
  manifest_path: Path
  mission_state_digests_sha256: tuple[str, ...] = ()
  mission_state_artifact_path: str | None = None

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'product': self.product,
      'direction_frame_id': self.direction_frame_id,
      'wavelength_index': self.wavelength_index,
      'wavelength_m': self.wavelength_m,
      'times_s': list(self.times_s),
      'source_result_ids': list(self.source_result_ids),
      'selected_direction_indices': list(self.selected_direction_indices),
      'binning': {
        'azimuth_bin_count': self.binning.azimuth_bin_count,
        'elevation_bin_count': self.binning.elevation_bin_count,
      },
      'mission_state_digests_sha256': list(self.mission_state_digests_sha256),
      'mission_state_artifact_path': self.mission_state_artifact_path,
      'artifacts': [artifact.model_dump() for artifact in self.artifacts],
      'guardrails': list(self.guardrails),
    }
  ####

  def canonical_json(self) -> str:
    return json.dumps(
      self.model_dump(),
      allow_nan=False,
      ensure_ascii=True,
      indent=2,
      sort_keys=True,
    ) + '\n'
  ####
####


def _load_json(path: str | Path) -> dict[str, Any]:
  payload = json.loads(Path(path).read_text(encoding='utf-8'))
  if not isinstance(payload, dict):
    raise ValueError(f'{path} must contain a JSON object')
  ####
  return payload
####


def load_signature_table_asset(path: str | Path) -> SignatureTableDefinition:
  """Load a raw provider definition or the wrapped v1 signature asset."""

  asset_path = Path(path)
  raw_bytes = asset_path.read_bytes()
  payload = json.loads(raw_bytes.decode('utf-8'))
  if not isinstance(payload, dict):
    raise ValueError(f'{path} must contain a JSON object')
  ####
  if 'definition' in payload:
    schema = payload.get('asset_schema')
    if schema is not None and schema != _SIGNATURE_ASSET_SCHEMA:
      raise ValueError(f'unsupported signature asset schema: {schema}')
    ####
    payload = payload['definition']
  elif 'asset_schema' in payload:
    schema = payload.pop('asset_schema')
    if schema != _SIGNATURE_ASSET_SCHEMA:
      raise ValueError(f'unsupported signature asset schema: {schema}')
    ####
  ####
  if not isinstance(payload, dict):
    raise ValueError('signature table definition must be a JSON object')
  ####
  definition_payload = dict(payload)
  definition_payload.pop('asset_sha256', None)
  definition = SignatureTableDefinition(**definition_payload)
  return replace(definition, asset_sha256=hashlib.sha256(raw_bytes).hexdigest())
####


def write_signature_table_asset(definition: SignatureTableDefinition, path: str | Path) -> Path:
  """Write a canonical wrapped v1 signature asset."""

  if not isinstance(definition, SignatureTableDefinition):
    raise ProviderConfigurationError('definition must be SignatureTableDefinition')
  ####
  output = Path(path)
  output.parent.mkdir(parents=True, exist_ok=True)
  definition_payload = asdict(definition)
  definition_payload.pop('asset_sha256', None)
  payload = {
    'asset_schema': _SIGNATURE_ASSET_SCHEMA,
    'definition': definition_payload,
  }
  output.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
  return output
####


def load_spectral_signature_request(path: str | Path) -> SpectralSignatureRequest:
  """Load a raw request or the wrapped v1 request asset."""

  payload = _load_json(path)
  if 'request' in payload:
    schema = payload.get('request_schema')
    if schema is not None and schema != _SIGNATURE_REQUEST_SCHEMA:
      raise ValueError(f'unsupported signature request schema: {schema}')
    ####
    payload = payload['request']
  elif 'request_schema' in payload:
    schema = payload.pop('request_schema')
    if schema != _SIGNATURE_REQUEST_SCHEMA:
      raise ValueError(f'unsupported signature request schema: {schema}')
    ####
  ####
  if not isinstance(payload, dict):
    raise ValueError('signature request must be a JSON object')
  ####
  return SpectralSignatureRequest(**payload)
####


def evaluate_signature_table_asset(
    definition: SignatureTableDefinition,
    request: SpectralSignatureRequest,
    *,
    configuration: SignatureTableConfiguration | None = None,
    time_s: float = 0.0,
) -> SpectralSignatureResult:
  """Evaluate one lookup asset through the public lifecycle."""

  if not isinstance(definition, SignatureTableDefinition):
    raise ProviderConfigurationError('definition must be SignatureTableDefinition')
  ####
  if not isinstance(request, SpectralSignatureRequest):
    raise ProviderConfigurationError('request must be SpectralSignatureRequest')
  ####
  provider = SignatureTableProvider(configuration)
  session = provider.create_session(definition=definition)
  snapshot = session.create_snapshot(
    time_s=time_s,
    source_pose=Pose(
      frame_id='world',
      translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    dynamic_state={},
    ambient_state={},
  )
  try:
    return snapshot.evaluate(SPECTRAL_RADIANT_INTENSITY_V1, request)
  finally:
    session.close()
  ####
####


def write_signature_result_json(result: SpectralSignatureResult, path: str | Path) -> Path:
  output = Path(path)
  output.parent.mkdir(parents=True, exist_ok=True)
  output.write_text(result.model_dump_json(indent=2), encoding='utf-8')
  return output
####


def _direction_cosines(definition: SignatureTableDefinition, request: SpectralSignatureRequest) -> tuple[float, ...]:
  return tuple(
    sum(direction[axis] * definition.axis_direction[axis] for axis in range(3))
    for direction in request.source_to_observer_directions
  )
####


def _validate_export_binding(
    definition: SignatureTableDefinition,
    request: SpectralSignatureRequest,
    result: SpectralSignatureResult,
) -> None:
  """Validate the axes and lineage before labeling a result for export."""
  SignatureTimelineSample(request=request, result=result)
  definition_payload = asdict(definition)
  definition_payload.pop('asset_sha256', None)
  if result.metadata.provenance.model_lineage_id != canonical_digest(definition_payload):
    raise ValueError('signature result lineage does not match the table definition')
  ####
####


def write_signature_result_csv(
    definition: SignatureTableDefinition,
    request: SpectralSignatureRequest,
    result: SpectralSignatureResult,
    path: str | Path,
) -> Path:
  """Write one long-form row per direction/wavelength sample."""

  _validate_export_binding(definition, request, result)
  output = Path(path)
  output.parent.mkdir(parents=True, exist_ok=True)
  direction_cosines = _direction_cosines(definition, request)
  with output.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow((
      'direction_index',
      'direction_x',
      'direction_y',
      'direction_z',
      'direction_cosine',
      'wavelength_m',
      'spectral_radiant_intensity_w_sr_m',
      'valid',
      'status_code',
      'absolute_standard_uncertainty_w_sr_m',
    ))
    for direction_index, direction in enumerate(request.source_to_observer_directions):
      uncertainty_row = (
        result.absolute_standard_uncertainty[direction_index]
        if result.absolute_standard_uncertainty is not None
        else (None,) * len(request.wavelengths_m)
      )
      for wavelength_index, wavelength in enumerate(request.wavelengths_m):
        writer.writerow((
          direction_index,
          *direction,
          direction_cosines[direction_index],
          wavelength,
          result.spectral_radiant_intensity[direction_index][wavelength_index],
          result.validity_mask[direction_index][wavelength_index],
          result.direction_status[direction_index].code.value,
          uncertainty_row[wavelength_index],
        ))
      ####
    ####
  ####
  return output
####


def _matplotlib():
  try:
    from matplotlib import pyplot as plt
  except ImportError as error:
    raise RuntimeError('signature plots require the optional plot dependency: pip install .[plot]') from error
  ####
  return plt
####


def render_signature_plots(
    definition: SignatureTableDefinition,
    request: SpectralSignatureRequest,
    result: SpectralSignatureResult,
    output_dir: str | Path,
) -> tuple[Path, Path, Path]:
  """Render spectrum, angular-cut, and wavelength-angle heatmap PNGs."""

  _validate_export_binding(definition, request, result)
  plt = _matplotlib()
  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  wavelengths_um = tuple(wavelength * 1.0e6 for wavelength in request.wavelengths_m)
  direction_cosines = _direction_cosines(definition, request)
  valid_values = [
    [value if result.validity_mask[row_index][column_index] else float('nan') for column_index, value in enumerate(row)]
    for row_index, row in enumerate(result.spectral_radiant_intensity)
  ]

  spectrum_figure, spectrum_axes = plt.subplots(figsize=(8.0, 5.0))
  try:
    for row_index, (values, direction_cosine) in enumerate(zip(valid_values, direction_cosines, strict=True)):
      spectrum_axes.plot(wavelengths_um, values, marker='o', label=f'direction {row_index} (μ={direction_cosine:.3f})')
      if result.absolute_standard_uncertainty is not None:
        uncertainty = result.absolute_standard_uncertainty[row_index]
        lower = tuple(value - error if isfinite(value) else float('nan') for value, error in zip(values, uncertainty, strict=True))
        upper = tuple(value + error if isfinite(value) else float('nan') for value, error in zip(values, uncertainty, strict=True))
        spectrum_axes.fill_between(wavelengths_um, lower, upper, alpha=0.12)
      ####
    ####
    spectrum_axes.set_title('Spectral radiant intensity')
    spectrum_axes.set_xlabel('Wavelength [μm]')
    spectrum_axes.set_ylabel('Jλ [W sr⁻¹ m⁻¹]')
    spectrum_axes.grid(True, alpha=0.25)
    spectrum_axes.legend()
    spectrum_figure.tight_layout()
    spectrum_path = output / 'signature_spectrum.png'
    spectrum_figure.savefig(spectrum_path, dpi=140)
  finally:
    plt.close(spectrum_figure)
  ####

  angular_figure, angular_axes = plt.subplots(figsize=(8.0, 5.0))
  try:
    sorted_indices = tuple(sorted(range(len(direction_cosines)), key=direction_cosines.__getitem__))
    if len(request.wavelengths_m) <= 4:
      angular_wavelength_indices = tuple(range(len(request.wavelengths_m)))
    else:
      angular_wavelength_indices = tuple(dict.fromkeys((0, len(request.wavelengths_m) // 2, len(request.wavelengths_m) - 1)))
    ####
    for wavelength_index in angular_wavelength_indices:
      angular_axes.plot(
        tuple(direction_cosines[index] for index in sorted_indices),
        tuple(valid_values[index][wavelength_index] for index in sorted_indices),
        marker='o',
        label=f'{wavelengths_um[wavelength_index]:g} μm',
      )
    ####
    angular_axes.set_title('Angular signature lookup')
    angular_axes.set_xlabel('Direction cosine to source axis [1]')
    angular_axes.set_ylabel('Jλ [W sr⁻¹ m⁻¹]')
    angular_axes.grid(True, alpha=0.25)
    angular_axes.legend()
    angular_figure.tight_layout()
    angular_path = output / 'signature_angular.png'
    angular_figure.savefig(angular_path, dpi=140)
  finally:
    plt.close(angular_figure)
  ####

  heatmap_figure, heatmap_axes = plt.subplots(figsize=(8.0, 5.0))
  try:
    sorted_cosines = tuple(direction_cosines[index] for index in sorted_indices)
    matrix = tuple(tuple(valid_values[index]) for index in sorted_indices)
    image = heatmap_axes.pcolormesh(wavelengths_um, sorted_cosines, matrix, shading='auto')
    heatmap_figure.colorbar(image, ax=heatmap_axes, label='Jλ [W sr⁻¹ m⁻¹]')
    heatmap_axes.set_title('Spectral/angular lookup')
    heatmap_axes.set_xlabel('Wavelength [μm]')
    heatmap_axes.set_ylabel('Direction cosine to source axis [1]')
    heatmap_figure.tight_layout()
    heatmap_path = output / 'signature_heatmap.png'
    heatmap_figure.savefig(heatmap_path, dpi=140)
  finally:
    plt.close(heatmap_figure)
  ####
  return spectrum_path, angular_path, heatmap_path
####


def _timeline_plot_dependencies() -> tuple[Any, Any]:
  try:
    from matplotlib import pyplot as plt
    import numpy as np
  except ImportError as error:
    raise RuntimeError(
      'signature timeline galleries require the optional plot dependency: pip install .[plot]'
    ) from error
  ####
  return plt, np
####


def _plain_json_value(value: object) -> object:
  if isinstance(value, Mapping):
    if any(not isinstance(key, str) for key in value):
      raise TypeError('mission state mappings must use string keys')
    ####
    return {key: _plain_json_value(item) for key, item in value.items()}
  ####
  if isinstance(value, (tuple, list)):
    return [_plain_json_value(item) for item in value]
  ####
  if isinstance(value, float) and not isfinite(value):
    raise ValueError('mission state values must be finite')
  ####
  if value is None or isinstance(value, (str, bool, int, float)):
    return value
  ####
  raise TypeError(f'mission state value is not JSON-compatible: {type(value).__name__}')
####


def _mission_state_payloads(
  timeline: SignatureTimeline,
  mission_states: Sequence[MissionState] | None,
) -> tuple[dict[str, Any], ...] | None:
  if mission_states is None:
    return None
  ####
  from exhaust_plume.products.mission_timeline import (
    MissionState as RuntimeMissionState,
    mission_state_digest_sha256,
  )

  if isinstance(mission_states, (str, bytes)):
    raise TypeError('mission_states must be a sequence of MissionState values')
  ####
  try:
    states = tuple(mission_states)
  except TypeError as error:
    raise TypeError('mission_states must be a sequence of MissionState values') from error
  ####
  if len(states) != len(timeline.samples):
    raise ValueError('mission_states must contain one state for each Signature sample')
  ####
  payloads: list[dict[str, Any]] = []
  for state, sample in zip(states, timeline.samples, strict=True):
    if not isinstance(state, RuntimeMissionState):
      raise TypeError('mission_states entries must be MissionState values')
    ####
    snapshot = sample.result.metadata.snapshot
    if state.time_s != sample.time_s or snapshot.time_s != state.time_s:
      raise ValueError('mission state time must match its exact Signature sample')
    ####
    if snapshot.source_pose != state.source_pose:
      raise ValueError('mission state pose must match its exact Signature sample')
    ####
    provenance = sample.result.metadata.provenance.metadata
    dynamic_state: dict[str, object] = {
      key: provenance.get(key)
      for key in ('flow_model_lane', 'flow_model_id', 'optical_profile_id')
    }
    if any(not isinstance(value, str) or not value for value in dynamic_state.values()):
      raise ValueError('Signature lineage must identify its flow and optical profile')
    ####
    dynamic_state['caller_dynamic_state'] = state.snapshot_dynamic_state()
    if snapshot.dynamic_state_digest_sha256 != canonical_digest(dynamic_state):
      raise ValueError('mission dynamic state must match its exact Signature sample')
    ####
    if snapshot.ambient_state_digest_sha256 != canonical_digest(state.snapshot_ambient_state()):
      raise ValueError('mission ambient state must match its exact Signature sample')
    ####
    state_digest = mission_state_digest_sha256(state)
    if sample.result.metadata.provenance.metadata.get(
      'mission_signature_input_state_digest_sha256'
    ) != state_digest:
      raise ValueError('mission state must match the Signature input-state lineage')
    ####
    payloads.append({
      'time_s': state.time_s,
      'source_result_id': sample.result.metadata.result_id,
      'state_digest_sha256': state_digest,
      'position_frame_id': state.source_pose.frame_id,
      'position_m': list(state.source_pose.translation_m),
      'rotation_xyzw': list(state.source_pose.rotation_xyzw),
      'geopotential_altitude_m': state.geopotential_altitude_m,
      'throttle_fraction': state.throttle_fraction,
      'remaining_propellant_mass_kg': state.remaining_propellant_mass_kg,
      'operating_point_id': state.operating_point_id,
      'dynamic_state': _plain_json_value(state.dynamic_state),
      'ambient_state': _plain_json_value(state.ambient_state),
    })
  ####
  return tuple(payloads)
####


def _write_signature_timeline_tables(
  timeline: SignatureTimeline,
  selected_direction_indices: Sequence[int],
  wavelength_index: int,
  output: Path,
) -> tuple[Path, Path]:
  direction_path = output / 'signature_timeline_direction_series.csv'
  with direction_path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow((
      'time_s',
      'direction_index',
      'direction_x',
      'direction_y',
      'direction_z',
      'azimuth_deg',
      'elevation_deg',
      'wavelength_m',
      'spectral_radiant_intensity_w_sr_m',
      'absolute_standard_uncertainty_w_sr_m',
      'valid',
      'status_code',
      'source_result_id',
    ))
    for sample in timeline.samples:
      for direction_index in selected_direction_indices:
        series_value = sample.result.spectral_radiant_intensity[direction_index][wavelength_index]
        valid = sample.result.validity_mask[direction_index][wavelength_index]
        direction = timeline.directions[direction_index]
        coordinates = direction_to_azimuth_elevation(direction)
        uncertainty = (
          sample.result.absolute_standard_uncertainty[direction_index][wavelength_index]
          if valid and sample.result.absolute_standard_uncertainty is not None
          else None
        )
        writer.writerow((
          sample.time_s,
          direction_index,
          *direction,
          coordinates.azimuth_deg,
          coordinates.elevation_deg,
          timeline.wavelengths_m[wavelength_index],
          series_value if valid else None,
          uncertainty,
          valid,
          sample.result.direction_status[direction_index].code.value,
          sample.result.metadata.result_id,
        ))
      ####
    ####
  ####

  trajectory_path = output / 'signature_source_trajectory.csv'
  trajectory = timeline.source_trajectory()
  with trajectory_path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(('time_s', 'frame_id', 'x_m', 'y_m', 'z_m', 'source_result_id'))
    for sample, position in zip(timeline.samples, trajectory.positions_m, strict=True):
      writer.writerow((sample.time_s, trajectory.frame_id, *position, sample.result.metadata.result_id))
    ####
  ####
  return direction_path, trajectory_path
####



def _write_signature_timeline_interactive_html(
  timeline: SignatureTimeline,
  heatmaps: Sequence[SignatureAngularHeatmap],
  output_path: Path,
  mission_state_payloads: Sequence[dict[str, Any]] | None = None,
) -> None:
  """Write a no-network viewer linking exact-time angular maps to source pose."""

  trajectory = timeline.source_trajectory()
  payload = {
    'times_s': list(timeline.times_s),
    'direction_frame_id': timeline.direction_frame_id,
    'position_frame_id': trajectory.frame_id,
    'wavelength_m': timeline.wavelengths_m[heatmaps[0].wavelength_index],
    'azimuth_bin_count': heatmaps[0].binning.azimuth_bin_count,
    'elevation_bin_count': heatmaps[0].binning.elevation_bin_count,
    'source_result_ids': [
      sample.result.metadata.result_id for sample in timeline.samples
    ],
    'positions_m': [list(point) for point in trajectory.positions_m],
    'mission_states': (
      None
      if mission_state_payloads is None
      else list(mission_state_payloads)
    ),
    'frames': [
      {
        'valid_direction_count': heatmap.valid_direction_count,
        'invalid_direction_count': heatmap.invalid_direction_count,
        'values': [
          [
            heatmap.cell_at(azimuth_index, elevation_index)
            .mean_spectral_radiant_intensity_w_sr_m
            for azimuth_index in range(heatmap.binning.azimuth_bin_count)
          ]
          for elevation_index in range(heatmap.binning.elevation_bin_count)
        ],
      }
      for heatmap in heatmaps
    ],
  }
  serialized = json.dumps(
    payload,
    allow_nan=False,
    separators=(',', ':'),
  ).replace('<', '\\u003c')
  document = '''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Signature time and angle viewer</title>
  <style>
    :root { color-scheme: light dark; font: 15px system-ui, sans-serif; }
    body { margin: 1.25rem auto; padding: 0 1rem; max-width: 1100px; }
    h1 { margin-bottom: .25rem; }
    .muted { opacity: .75; }
    .controls { display: flex; gap: 1rem; align-items: center; flex-wrap: wrap; }
    input[type=range] { flex: 1 1 20rem; }
    .views { display: grid; grid-template-columns: minmax(0, 3fr) minmax(16rem, 2fr); gap: 1rem; }
    canvas { display: block; width: 100%; height: auto; border: 1px solid #8888; }
    .scale { display: grid; grid-template-columns: auto 1fr auto; gap: .5rem; align-items: center; }
    .colorbar { height: 12px; background: linear-gradient(90deg, #000004, #3b0f70, #8c2981, #de4968, #fe9f6d, #fcfdbf); }
    @media (max-width: 760px) { .views { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <h1>Signature angular response over sampled time</h1>
  <p id="summary" class="muted"></p>
  <div class="controls">
    <label for="sample">Exact sample</label>
    <input id="sample" type="range" min="0" step="1" value="0">
    <output id="time" for="sample" aria-live="polite"></output>
  </div>
  <p id="lineage" aria-live="polite"></p>
  <div class="views">
    <section>
      <h2>Azimuth/elevation display bins</h2>
      <canvas id="angular" width="760" height="470" aria-label="Angular spectral radiant intensity heatmap"></canvas>
      <div class="scale"><span id="scale-min"></span><div class="colorbar"></div><span id="scale-max"></span></div>
      <p class="muted">Jλ [W sr⁻¹ m⁻¹]</p>
      <p class="muted">Gray cells contain no valid direction samples. Bin means are display aggregates; direction vectors remain in the source result.</p>
    </section>
    <section>
      <h2>Source pose projection</h2>
      <canvas id="trajectory" width="480" height="300" aria-label="Source trajectory projected onto frame x and z coordinates"></canvas>
      <p id="pose" class="muted"></p>
      <p id="mission-state" class="muted" aria-live="polite"></p>
      <details id="mission-state-details" hidden>
        <summary>Exact dynamic and ambient state inputs</summary>
        <pre id="mission-state-context"></pre>
      </details>
    </section>
  </div>
  <script id="timeline-data" type="application/json">__DATA__</script>
  <script>
    'use strict';
    const data = JSON.parse(document.getElementById('timeline-data').textContent);
    const slider = document.getElementById('sample');
    const timeLabel = document.getElementById('time');
    const angular = document.getElementById('angular');
    const angularContext = angular.getContext('2d');
    const trajectoryCanvas = document.getElementById('trajectory');
    const trajectoryContext = trajectoryCanvas.getContext('2d');
    const allValues = data.frames.flatMap(frame => frame.values.flat()).filter(value => value !== null);
    const valueMin = allValues.length ? Math.min(...allValues) : 0;
    const valueMax = allValues.length ? Math.max(...allValues) : 1;
    document.getElementById('scale-min').textContent = allValues.length ? valueMin.toExponential(3) : 'no valid cells';
    document.getElementById('scale-max').textContent = allValues.length ? valueMax.toExponential(3) : 'no valid cells';
    const stops = [[0, 4, 4], [59, 15, 112], [140, 41, 129], [222, 73, 104], [254, 159, 109], [252, 253, 191]];
    slider.max = String(data.times_s.length - 1);
    document.getElementById('summary').textContent =
      `λ=${data.wavelength_m * 1e6} μm · direction frame=${data.direction_frame_id} · position frame=${data.position_frame_id} · exact samples only`;
    function color(value) {
      const fraction = valueMax === valueMin ? 0.5 : Math.max(0, Math.min(1, (value - valueMin) / (valueMax - valueMin)));
      const position = fraction * (stops.length - 1);
      const index = Math.min(stops.length - 2, Math.floor(position));
      const local = position - index;
      const rgb = stops[index].map((channel, i) => Math.round(channel + local * (stops[index + 1][i] - channel)));
      return `rgb(${rgb.join(',')})`;
    }
    function drawAngular(index) {
      const frame = data.frames[index];
      const width = angular.width, height = angular.height;
      const left = 58, top = 18, plotWidth = width - 78, plotHeight = height - 72;
      const cellWidth = plotWidth / data.azimuth_bin_count;
      const cellHeight = plotHeight / data.elevation_bin_count;
      angularContext.clearRect(0, 0, width, height);
      angularContext.fillStyle = '#555';
      angularContext.fillRect(left, top, plotWidth, plotHeight);
      for (let elevation = 0; elevation < data.elevation_bin_count; elevation += 1) {
        for (let azimuth = 0; azimuth < data.azimuth_bin_count; azimuth += 1) {
          const value = frame.values[elevation][azimuth];
          if (value === null) continue;
          angularContext.fillStyle = color(value);
          angularContext.fillRect(left + azimuth * cellWidth, top + (data.elevation_bin_count - 1 - elevation) * cellHeight, Math.ceil(cellWidth), Math.ceil(cellHeight));
        }
      }
      angularContext.strokeStyle = '#888';
      angularContext.strokeRect(left, top, plotWidth, plotHeight);
      angularContext.fillStyle = getComputedStyle(document.body).color;
      angularContext.textAlign = 'center';
      for (let tick = 0; tick <= 4; tick += 1) {
        const x = left + plotWidth * tick / 4;
      angularContext.fillText(String(-180 + 90 * tick), x, top + plotHeight + 20);
      }
      for (let tick = 0; tick <= 2; tick += 1) {
      const y = top + plotHeight * (1 - tick / 2);
      angularContext.textAlign = 'right';
      angularContext.fillText(String(-90 + 90 * tick), left - 8, y + 3);
      }
      angularContext.textAlign = 'center';
      angularContext.save();
      angularContext.translate(16, top + plotHeight / 2);
      angularContext.rotate(-Math.PI / 2);
      angularContext.fillText('elevation [deg]', 0, 0);
      angularContext.restore();
      angularContext.fillText('azimuth [deg]', left + plotWidth / 2, height - 8);
    }
    function drawTrajectory(index) {
      const positions = data.positions_m;
      const width = trajectoryCanvas.width, height = trajectoryCanvas.height;
      const left = 48, top = 18, plotWidth = width - 68, plotHeight = height - 58;
      const xs = positions.map(point => point[0]);
      const zs = positions.map(point => point[2]);
      const xSpan = Math.max(...xs) - Math.min(...xs) || 1;
      const zSpan = Math.max(...zs) - Math.min(...zs) || 1;
      const x = value => left + (value - Math.min(...xs)) / xSpan * plotWidth;
      const y = value => top + plotHeight - (value - Math.min(...zs)) / zSpan * plotHeight;
      trajectoryContext.clearRect(0, 0, width, height);
      trajectoryContext.strokeStyle = '#888';
      trajectoryContext.strokeRect(left, top, plotWidth, plotHeight);
      trajectoryContext.beginPath();
      positions.forEach((point, pointIndex) => {
        if (pointIndex === 0) trajectoryContext.moveTo(x(point[0]), y(point[2]));
        else trajectoryContext.lineTo(x(point[0]), y(point[2]));
      });
      trajectoryContext.strokeStyle = '#4788c7';
      trajectoryContext.lineWidth = 2;
      trajectoryContext.stroke();
      trajectoryContext.fillStyle = '#d43f5e';
      trajectoryContext.beginPath();
      trajectoryContext.arc(x(positions[index][0]), y(positions[index][2]), 6, 0, 2 * Math.PI);
      trajectoryContext.fill();
      trajectoryContext.fillStyle = getComputedStyle(document.body).color;
      trajectoryContext.textAlign = 'center';
      trajectoryContext.fillText('x [m]', left + plotWidth / 2, height - 8);
      trajectoryContext.save();
      trajectoryContext.translate(14, top + plotHeight / 2);
      trajectoryContext.rotate(-Math.PI / 2);
      trajectoryContext.fillText('z [m]', 0, 0);
      trajectoryContext.restore();
    }
    function selectSample() {
      const index = Number(slider.value);
      const frame = data.frames[index];
      const position = data.positions_m[index];
      timeLabel.textContent = `t=${data.times_s[index]} s`;
      document.getElementById('lineage').textContent =
        `${frame.valid_direction_count} valid · ${frame.invalid_direction_count} invalid direction samples · result ${data.source_result_ids[index]}`;
      document.getElementById('pose').textContent =
        `Position frame ${data.position_frame_id}; source pose (x, y, z)=(${position.map(value => value.toPrecision(6)).join(', ')}) m. Plot shows the x–z coordinate projection.`;
      const missionState = data.mission_states ? data.mission_states[index] : null;
      const missionStateLabel = document.getElementById('mission-state');
      const missionStateDetails = document.getElementById('mission-state-details');
      if (missionState) {
        const fields = [
          `altitude=${missionState.geopotential_altitude_m ?? 'unspecified'} m`,
          `throttle=${missionState.throttle_fraction ?? 'unspecified'}`,
          `propellant=${missionState.remaining_propellant_mass_kg ?? 'unspecified'} kg`,
          `operating point=${missionState.operating_point_id ?? 'unspecified'}`,
          `state=${missionState.state_digest_sha256}`
        ];
        missionStateLabel.textContent = `Exact mission state · ${fields.join(' · ')}`;
        document.getElementById('mission-state-context').textContent = JSON.stringify({
          dynamic_state: missionState.dynamic_state,
          ambient_state: missionState.ambient_state
        }, null, 2);
        missionStateDetails.hidden = false;
      } else {
        missionStateLabel.textContent = 'Mission-state telemetry was not attached to this Signature timeline.';
        missionStateDetails.hidden = true;
      }
      drawAngular(index);
      drawTrajectory(index);
    }
    slider.addEventListener('input', selectSample);
    selectSample();
  </script>
</body>
</html>
'''.replace('__DATA__', serialized)
  output_path.write_text(document, encoding='utf-8')
####


def render_signature_timeline_gallery(
  timeline: SignatureTimeline,
  output_dir: str | Path,
  *,
  wavelength_index: int = 0,
  direction_indices: Sequence[int] | None = None,
  binning: SignatureAngularBinning | None = None,
  mission_states: Sequence[MissionState] | None = None,
) -> SignatureTimelineGalleryManifest:
  """Render exact-time angular, direction-series, and source-trajectory views.

  The gallery is a presentation layer over :class:`SignatureTimeline`.  It
  never interpolates time, fills an invalid sample with zero, or changes the
  direction frame.  Heatmap cells are display aggregates in the declared
  azimuth/elevation convention; the source-result IDs and CSV tables retain
  the exact product lineage behind every view. When mission states are
  supplied, they must match the exact signature snapshots and their
  state-bound input digests; the viewer then exposes altitude, throttle,
  propellant, operating point, and caller-owned dynamic/ambient state.
  """

  if not isinstance(timeline, SignatureTimeline):
    raise TypeError('timeline must be SignatureTimeline')
  ####
  mission_payloads = _mission_state_payloads(timeline, mission_states)
  selected_binning = binning or SignatureAngularBinning()
  if not isinstance(selected_binning, SignatureAngularBinning):
    raise TypeError('binning must be SignatureAngularBinning or None')
  ####
  selected_direction_indices = tuple(
    range(len(timeline.directions))
    if direction_indices is None
    else direction_indices
  )
  if not selected_direction_indices:
    raise ValueError('direction_indices must contain at least one direction')
  ####
  series = tuple(
    build_signature_direction_series(
      timeline,
      direction_index=direction_index,
      wavelength_index=wavelength_index,
    )
    for direction_index in selected_direction_indices
  )
  heatmaps = tuple(
    build_signature_angular_heatmap(
      timeline,
      time_s=time_s,
      wavelength_index=wavelength_index,
      binning=selected_binning,
    )
    for time_s in timeline.times_s
  )
  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  plt, np = _timeline_plot_dependencies()

  finite_heatmap_values = tuple(
    cell.mean_spectral_radiant_intensity_w_sr_m
    for heatmap in heatmaps
    for cell in heatmap.cells
    if cell.mean_spectral_radiant_intensity_w_sr_m is not None
  )
  if finite_heatmap_values:
    heatmap_min = min(finite_heatmap_values)
    heatmap_max = max(finite_heatmap_values)
    if heatmap_min == heatmap_max:
      heatmap_max = heatmap_min + 1.0
    ####
  else:
    heatmap_min, heatmap_max = 0.0, 1.0
  ####

  heatmap_columns = min(4, len(heatmaps))
  heatmap_rows = (len(heatmaps) + heatmap_columns - 1) // heatmap_columns
  heatmap_figure, heatmap_axes = plt.subplots(
    heatmap_rows,
    heatmap_columns,
    figsize=(4.4 * heatmap_columns, 3.8 * heatmap_rows),
    squeeze=False,
    constrained_layout=True,
  )
  try:
    heatmap_axes_flat = tuple(axis for row in heatmap_axes for axis in row)
    from matplotlib.patches import Rectangle
    heatmap_image = None
    for heatmap, axis in zip(
      heatmaps,
      heatmap_axes_flat[:len(heatmaps)],
      strict=True,
    ):
      matrix = np.asarray([
        [
          cell.mean_spectral_radiant_intensity_w_sr_m
          if cell.mean_spectral_radiant_intensity_w_sr_m is not None
          else float('nan')
          for cell in (
            heatmap.cell_at(azimuth_index, elevation_index)
            for azimuth_index in range(heatmap.binning.azimuth_bin_count)
          )
        ]
        for elevation_index in range(heatmap.binning.elevation_bin_count)
      ], dtype=float)
      heatmap_image = axis.imshow(
        np.ma.masked_invalid(matrix),
        origin='lower',
        extent=(-180.0, 180.0, -90.0, 90.0),
        aspect='auto',
        cmap='magma',
        vmin=heatmap_min,
        vmax=heatmap_max,
      )
      axis.set_title(
        f't={heatmap.time_s:g} s\n'
        f'valid={heatmap.valid_direction_count}, invalid={heatmap.invalid_direction_count}'
      )
      axis.set_xlabel('azimuth [deg]')
      axis.set_ylabel('elevation [deg]')
      for cell in heatmap.cells:
        if not cell.invalid_direction_indices:
          continue
        ####
        axis.add_patch(Rectangle(
          (
            -180.0 + cell.azimuth_index * 360.0 / selected_binning.azimuth_bin_count,
            -90.0 + cell.elevation_index * 180.0 / selected_binning.elevation_bin_count,
          ),
          360.0 / selected_binning.azimuth_bin_count,
          180.0 / selected_binning.elevation_bin_count,
          facecolor='none',
          edgecolor='#343a40',
          hatch='///',
          linewidth=0.35,
        ))
      ####
    ####
    for axis in heatmap_axes_flat[len(heatmaps):]:
      axis.set_visible(False)
    ####
    if heatmap_image is not None:
      heatmap_figure.colorbar(
        heatmap_image,
        ax=heatmap_axes_flat[:len(heatmaps)],
        label='Jλ [W sr⁻¹ m⁻¹]',
        shrink=0.88,
      )
    ####
    heatmap_figure.suptitle(
      f'Signature angular heatmaps | λ={timeline.wavelengths_m[wavelength_index] * 1.0e6:g} μm | '
      f'frame={timeline.direction_frame_id}'
    )
    heatmap_path = output / 'signature_timeline_heatmaps.png'
    heatmap_figure.savefig(heatmap_path, dpi=140)
  finally:
    plt.close(heatmap_figure)
  ####
  heatmap_cells_path = output / 'signature_timeline_heatmap_cells.csv'
  with heatmap_cells_path.open('w', newline='', encoding='utf-8') as handle:
    writer = csv.writer(handle, lineterminator='\n')
    writer.writerow((
      'time_s',
      'source_result_id',
      'wavelength_index',
      'wavelength_m',
      'direction_frame_id',
      'azimuth_bin_index',
      'elevation_bin_index',
      'azimuth_min_deg',
      'azimuth_max_deg',
      'elevation_min_deg',
      'elevation_max_deg',
      'sampled_direction_indices_json',
      'valid_direction_indices_json',
      'invalid_direction_indices_json',
      'mean_valid_spectral_radiant_intensity_W_sr_m',
      'valid_direction_standard_uncertainty_W_sr_m_json',
    ))
    for heatmap in heatmaps:
      sample = timeline.sample_at(heatmap.time_s)
      for cell in heatmap.cells:
        uncertainty = sample.result.absolute_standard_uncertainty
        valid_uncertainty = (
          None
          if uncertainty is None
          else [
            uncertainty[direction_index][wavelength_index]
            for direction_index in cell.valid_direction_indices
          ]
        )
        writer.writerow((
          heatmap.time_s,
          heatmap.source_result_id,
          wavelength_index,
          heatmap.wavelength_m,
          heatmap.direction_frame_id,
          cell.azimuth_index,
          cell.elevation_index,
          *cell.azimuth_bounds_deg,
          *cell.elevation_bounds_deg,
          json.dumps(cell.sampled_direction_indices, separators=(',', ':')),
          json.dumps(cell.valid_direction_indices, separators=(',', ':')),
          json.dumps(cell.invalid_direction_indices, separators=(',', ':')),
          cell.mean_spectral_radiant_intensity_w_sr_m,
          json.dumps(valid_uncertainty, separators=(',', ':'))
          if valid_uncertainty is not None
          else '',
        ))
      ####
    ####
  ####

  interactive_path = output / 'signature_timeline_interactive.html'
  _write_signature_timeline_interactive_html(
    timeline,
    heatmaps,
    interactive_path,
    mission_state_payloads=mission_payloads,
  )

  series_figure, series_axis = plt.subplots(figsize=(9.0, 5.6))
  try:
    for direction_series in series:
      values = tuple(
        value if valid else float('nan')
        for value, valid in zip(
          direction_series.spectral_radiant_intensity_w_sr_m,
          direction_series.validity_mask,
          strict=True,
        )
      )
      label = (
        f'dir {direction_series.direction_index} '
        f'(az={direction_series.angular_coordinates.azimuth_deg:g}°, '
        f'el={direction_series.angular_coordinates.elevation_deg:g}°)'
      )
      series_axis.plot(direction_series.times_s, values, marker='o', label=label)
      uncertainty = direction_series.absolute_standard_uncertainty_w_sr_m
      if any(value is not None for value in uncertainty):
        lower = tuple(
          value - error if value is not None and error is not None else float('nan')
          for value, error in zip(values, uncertainty, strict=True)
        )
        upper = tuple(
          value + error if value is not None and error is not None else float('nan')
          for value, error in zip(values, uncertainty, strict=True)
        )
        series_axis.fill_between(direction_series.times_s, lower, upper, alpha=0.12)
      ####
    ####
    series_axis.set_title(
      f'Signature direction traces | λ={timeline.wavelengths_m[wavelength_index] * 1.0e6:g} μm | '
      f'frame={timeline.direction_frame_id}'
    )
    series_axis.set_xlabel('time [s]')
    series_axis.set_ylabel('Jλ [W sr⁻¹ m⁻¹]')
    series_axis.grid(True, alpha=0.25)
    series_axis.legend(loc='best', fontsize='small')
    series_figure.tight_layout()
    series_path = output / 'signature_timeline_direction_series.png'
    series_figure.savefig(series_path, dpi=140)
  finally:
    plt.close(series_figure)
  ####

  trajectory = timeline.source_trajectory()
  trajectory_figure = plt.figure(figsize=(8.0, 6.0))
  try:
    trajectory_axis = trajectory_figure.add_subplot(111, projection='3d')
    x_values, y_values, z_values = zip(*trajectory.positions_m, strict=True)
    if len(trajectory.times_s) > 1:
      trajectory_axis.scatter(x_values, y_values, z_values, c=trajectory.times_s, cmap='viridis')
    else:
      trajectory_axis.scatter(x_values, y_values, z_values, color='tab:blue')
    ####
    trajectory_axis.plot(x_values, y_values, z_values, color='tab:blue', alpha=0.65)
    trajectory_axis.set_title(f'Signature source trajectory | frame={trajectory.frame_id}')
    trajectory_axis.set_xlabel('x [m]')
    trajectory_axis.set_ylabel('y [m]')
    trajectory_axis.set_zlabel('z [m]')
    trajectory_figure.tight_layout()
    trajectory_path = output / 'signature_source_trajectory.png'
    trajectory_figure.savefig(trajectory_path, dpi=140)
  finally:
    plt.close(trajectory_figure)
  ####

  direction_table, trajectory_table = _write_signature_timeline_tables(
    timeline,
    selected_direction_indices,
    wavelength_index,
    output,
  )
  spec_path = output / 'visualization_spec.json'
  spec_path.write_text(json.dumps({
    'schema': SIGNATURE_TIMELINE_GALLERY_SCHEMA,
    'direction_frame_id': timeline.direction_frame_id,
    'wavelength_index': wavelength_index,
    'wavelength_m': timeline.wavelengths_m[wavelength_index],
    'selected_direction_indices': list(selected_direction_indices),
    'binning': {
      'azimuth_bin_count': selected_binning.azimuth_bin_count,
      'elevation_bin_count': selected_binning.elevation_bin_count,
    },
    'times_s': list(timeline.times_s),
    'source_result_ids': [sample.result.metadata.result_id for sample in timeline.samples],
  }, indent=2, sort_keys=True) + '\n', encoding='utf-8')

  mission_state_path: Path | None = None
  mission_state_figure_path: Path | None = None
  if mission_payloads is not None:
    mission_state_path = output / 'signature_timeline_mission_states.csv'
    with mission_state_path.open('w', encoding='utf-8', newline='') as stream:
      writer = csv.writer(stream)
      writer.writerow((
        'time_s',
        'source_result_id',
        'state_digest_sha256',
        'position_frame_id',
        'x_m',
        'y_m',
        'z_m',
        'rotation_x',
        'rotation_y',
        'rotation_z',
        'rotation_w',
        'geopotential_altitude_m',
        'throttle_fraction',
        'remaining_propellant_mass_kg',
        'operating_point_id',
        'dynamic_state_json',
        'ambient_state_json',
      ))
      for state in mission_payloads:
        writer.writerow((
          state['time_s'],
          state['source_result_id'],
          state['state_digest_sha256'],
          state['position_frame_id'],
          *state['position_m'],
          *state['rotation_xyzw'],
          state['geopotential_altitude_m'],
          state['throttle_fraction'],
          state['remaining_propellant_mass_kg'],
          state['operating_point_id'],
          json.dumps(state['dynamic_state'], allow_nan=False, sort_keys=True),
          json.dumps(state['ambient_state'], allow_nan=False, sort_keys=True),
        ))
      ####
    ####
    if any(
      state[key] is not None
      for state in mission_payloads
      for key in (
        'geopotential_altitude_m',
        'throttle_fraction',
        'remaining_propellant_mass_kg',
      )
    ):
      telemetry_figure, telemetry_axes = plt.subplots(
        3,
        1,
        figsize=(9.0, 7.2),
        sharex=True,
        constrained_layout=True,
      )
      try:
        telemetry_channels = (
          ('geopotential_altitude_m', 'geopotential altitude [m]'),
          ('throttle_fraction', 'throttle fraction [1]'),
          ('remaining_propellant_mass_kg', 'remaining propellant [kg]'),
        )
        for axis, (key, label) in zip(telemetry_axes, telemetry_channels, strict=True):
          values = tuple(
            float('nan') if state[key] is None else state[key]
            for state in mission_payloads
          )
          if any(isfinite(value) for value in values):
            axis.plot(timeline.times_s, values, marker='o', linestyle='None')
            axis.set_ylabel(label)
            axis.grid(True, alpha=0.25)
          else:
            axis.text(0.5, 0.5, f'{label}: not supplied', ha='center', va='center', transform=axis.transAxes)
            axis.set_yticks(())
          ####
        ####
        telemetry_axes[-1].set_xlabel('exact mission sample time [s]')
        telemetry_figure.suptitle('Mission state supplied to Signature evaluation')
        mission_state_figure_path = output / 'signature_mission_state.png'
        telemetry_figure.savefig(mission_state_figure_path, dpi=140)
      finally:
        plt.close(telemetry_figure)
      ####
    ####
  ####

  artifacts = (
    GalleryArtifact('signature.timeline-heatmap-cells', heatmap_cells_path.name, 'text/csv'),
    GalleryArtifact('signature.timeline-heatmaps', heatmap_path.name, 'image/png'),
    GalleryArtifact(
      'signature.timeline-interactive',
      interactive_path.name,
      'text/html',
    ),
    GalleryArtifact('signature.timeline-direction-series', series_path.name, 'image/png'),
    GalleryArtifact('signature.source-trajectory', trajectory_path.name, 'image/png'),
    GalleryArtifact('signature.timeline-direction-table', direction_table.name, 'text/csv'),
    GalleryArtifact('signature.source-trajectory-table', trajectory_table.name, 'text/csv'),
    GalleryArtifact('signature.timeline-visualization-spec', spec_path.name, 'application/json'),
  )
  if mission_state_path is not None:
    artifacts += (
      GalleryArtifact('signature.mission-state-inputs', mission_state_path.name, 'text/csv'),
    )
  ####
  if mission_state_figure_path is not None:
    artifacts += (
      GalleryArtifact('signature.mission-state-tracks', mission_state_figure_path.name, 'image/png'),
    )
  ####
  guards = (
    'exact_sample_times_only_no_temporal_interpolation',
    'interactive_sample_selector_uses_exact_timeline_indices',
    'interactive_source_pose_plot_is_a_declared_frame_xz_projection',
    'invalid_signature_samples_are_masked_or_gapped_not_zero_filled',
    'invalid_angular_samples_are_hatched_and_unsampled_bins_remain_blank',
    'angular_heatmaps_are_display_bins_in_the_declared_direction_frame',
    'spectral_radiant_intensity_is_not_atmosphere_corrected_or_detector_response',
    'source_result_ids_and_status_codes_are_retained_for_each_sample',
    'mission_state_inputs_are_included_only_when_exact_snapshot_and_input_digests_match',
    'mission_state_track_plots_show_exact_samples_without_interpolating_between_them',
    'gallery_is_diagnostic_visualization_not_external_validation_evidence',
  )
  manifest = SignatureTimelineGalleryManifest(
    schema=SIGNATURE_TIMELINE_GALLERY_SCHEMA,
    product='signature-spectral-radiant-intensity-timeline',
    direction_frame_id=timeline.direction_frame_id,
    wavelength_index=wavelength_index,
    wavelength_m=timeline.wavelengths_m[wavelength_index],
    times_s=timeline.times_s,
    source_result_ids=tuple(sample.result.metadata.result_id for sample in timeline.samples),
    selected_direction_indices=selected_direction_indices,
    binning=selected_binning,
    artifacts=artifacts,
    guardrails=guards,
    manifest_path=output / 'gallery_manifest.json',
    mission_state_digests_sha256=(
      ()
      if mission_payloads is None
      else tuple(state['state_digest_sha256'] for state in mission_payloads)
    ),
    mission_state_artifact_path=(
      None if mission_state_path is None else mission_state_path.name
    ),
  )
  manifest.manifest_path.write_text(manifest.canonical_json(), encoding='utf-8')
  return manifest
####


def render_mission_signature_timeline_gallery(
  evaluator: MissionSignatureEvaluator,
  times_s: Sequence[float],
  output_dir: str | Path,
  *,
  wavelength_index: int = 0,
  direction_indices: Sequence[int] | None = None,
  binning: SignatureAngularBinning | None = None,
) -> SignatureTimelineGalleryManifest:
  """Evaluate exact mission states and render their linked Signature gallery.

  This composes caller-resolved mission state with the existing angular and
  trajectory views. It does not integrate vehicle dynamics or infer missing
  propulsion, atmosphere, chemistry, or radiation state.
  """

  from exhaust_plume.products.mission_timeline import MissionSignatureEvaluator

  if not isinstance(evaluator, MissionSignatureEvaluator):
    raise TypeError('evaluator must be MissionSignatureEvaluator')
  ####
  if isinstance(times_s, (str, bytes)):
    raise TypeError('times_s must be a sequence of mission times')
  ####
  try:
    requested_times = tuple(times_s)
  except TypeError as error:
    raise TypeError('times_s must be a sequence of mission times') from error
  ####
  if not requested_times:
    raise ValueError('times_s must contain at least one mission time')
  ####
  states = tuple(
    evaluator.timeline.sample_at(time_s)
    for time_s in requested_times
  )
  if any(
    second.time_s <= first.time_s
    for first, second in zip(states, states[1:])
  ):
    raise ValueError('mission gallery times must be strictly increasing')
  ####
  samples = tuple(
    evaluator.sample_at(state.time_s)
    for state in states
  )
  timeline = SignatureTimeline(tuple(
    SignatureTimelineSample(request=sample.request, result=sample.signature)
    for sample in samples
  ))
  return render_signature_timeline_gallery(
    timeline,
    output_dir,
    wavelength_index=wavelength_index,
    direction_indices=direction_indices,
    binning=binning,
    mission_states=tuple(sample.state for sample in samples),
  )
####
