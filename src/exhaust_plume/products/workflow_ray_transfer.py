"""Static and linked views for mission-time resolved ray radiance."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from enum import Enum
import hashlib
import html
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from exhaust_plume.products.mission_timeline import (
  MissionRayTransferSample,
  MissionRayTransferTimeline,
  mission_state_digest_sha256,
)

MISSION_RAY_TRANSFER_GALLERY_SCHEMA = "plume.visualization.mission-ray-transfer-gallery@1"

__all__ = (
  "MISSION_RAY_TRANSFER_GALLERY_SCHEMA",
  "MissionRayTransferGalleryArtifact",
  "MissionRayTransferGalleryManifest",
  "render_mission_ray_transfer_gallery",
)


@dataclass(frozen=True, slots=True)
class MissionRayTransferGalleryArtifact:
  """One generated gallery artifact and its content digest."""

  view_id: str
  path: str
  mime_type: str
  sha256: str

  def model_dump(self) -> dict[str, str]:
    return {
      "view_id": self.view_id,
      "path": self.path,
      "mime_type": self.mime_type,
      "sha256": self.sha256,
    }
  ####
####


@dataclass(frozen=True, slots=True)
class MissionRayTransferGalleryManifest:
  """Lineage and views for exact mission-time ray-transfer samples."""

  schema: str
  product: str
  source_position_frame_id: str
  ray_frame_id: str
  times_s: tuple[float, ...]
  wavelengths_m: tuple[float, ...]
  selected_wavelength_index: int
  selected_ray_indices: tuple[int, ...]
  source_result_ids: tuple[str, ...]
  snapshot_ids: tuple[str, ...]
  request_digests_sha256: tuple[str, ...]
  mission_state_digests_sha256: tuple[str, ...]
  artifacts: tuple[MissionRayTransferGalleryArtifact, ...]
  guardrails: tuple[str, ...]
  manifest_path: Path

  def model_dump(self) -> dict[str, Any]:
    return {
      "schema": self.schema,
      "product": self.product,
      "source_position_frame_id": self.source_position_frame_id,
      "ray_frame_id": self.ray_frame_id,
      "times_s": list(self.times_s),
      "wavelengths_m": list(self.wavelengths_m),
      "selected_wavelength_index": self.selected_wavelength_index,
      "selected_ray_indices": list(self.selected_ray_indices),
      "source_result_ids": list(self.source_result_ids),
      "snapshot_ids": list(self.snapshot_ids),
      "request_digests_sha256": list(self.request_digests_sha256),
      "mission_state_digests_sha256": list(self.mission_state_digests_sha256),
      "artifacts": [artifact.model_dump() for artifact in self.artifacts],
      "guardrails": list(self.guardrails),
    }
  ####

  def canonical_json(self) -> str:
    return json.dumps(
      self.model_dump(),
      allow_nan=False,
      ensure_ascii=True,
      indent=2,
      sort_keys=True,
    ) + "\n"
  ####
####


def _matplotlib() -> tuple[Any, Any]:
  try:
    import matplotlib
    matplotlib.use("Agg", force=True)
    from matplotlib import pyplot as plt
    import numpy as np
  except ImportError as error:
    raise RuntimeError(
      "mission ray-transfer galleries require the optional plot dependency: pip install .[plot]"
    ) from error
  ####
  return plt, np
####


def _plain(value: object) -> object:
  if isinstance(value, Mapping):
    return {str(key): _plain(item) for key, item in value.items()}
  ####
  if isinstance(value, (tuple, list)):
    return [_plain(item) for item in value]
  ####
  if isinstance(value, Enum):
    return _plain(value.value)
  ####
  return value
####


def _write_json(path: Path, payload: Mapping[str, Any]) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(payload, allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
  )
  return path
####


def _artifact(path: Path, root: Path, view_id: str, mime_type: str) -> MissionRayTransferGalleryArtifact:
  return MissionRayTransferGalleryArtifact(
    view_id=view_id,
    path=path.relative_to(root).as_posix(),
    mime_type=mime_type,
    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
  )
####


def _save_figure(plt: Any, figure: Any, path: Path) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  if not figure.get_constrained_layout():
    figure.tight_layout()
  ####
  figure.savefig(path, dpi=140)
  plt.close(figure)
  return path
####


def _ray_geometry(
  sample: MissionRayTransferSample,
) -> tuple[
  list[tuple[float, float, float]],
  list[tuple[tuple[float, float, float], tuple[float, float, float]]],
]:
  points: list[tuple[float, float, float]] = []
  segments: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
  for origin, direction, t_min, t_max in zip(
    sample.request.ray_origins_m,
    sample.request.ray_directions,
    sample.request.ray_t_min_m,
    sample.request.ray_t_max_m,
    strict=True,
  ):
    origin_point = (float(origin[0]), float(origin[1]), float(origin[2]))
    direction_vector = (
      float(direction[0]),
      float(direction[1]),
      float(direction[2]),
    )
    start = (
      origin_point[0] + t_min * direction_vector[0],
      origin_point[1] + t_min * direction_vector[1],
      origin_point[2] + t_min * direction_vector[2],
    )
    end = (
      origin_point[0] + t_max * direction_vector[0],
      origin_point[1] + t_max * direction_vector[1],
      origin_point[2] + t_max * direction_vector[2],
    )
    segments.append((start, end))
    points.extend((origin_point, start, end))
  ####
  return points, segments
####


def _render_ray_geometry(sample: MissionRayTransferSample, path: Path) -> Path:
  plt, _ = _matplotlib()
  figure, axes = plt.subplots(
    1, 3, figsize=(13.0, 4.4), constrained_layout=True
  )
  _, segments = _ray_geometry(sample)
  projections = ((0, 1, "XY"), (0, 2, "XZ"), (1, 2, "YZ"))
  for axis, (horizontal, vertical, plane) in zip(axes, projections, strict=True):
    for ray_index, (start, end) in enumerate(segments):
      valid = sample.result.ray_status[ray_index].code.value == "ok"
      color = "#2563eb" if valid else "#9ca3af"
      axis.plot(
        (start[horizontal], end[horizontal]),
        (start[vertical], end[vertical]),
        color=color,
        linewidth=1.5,
        alpha=0.85,
      )
      origin = sample.request.ray_origins_m[ray_index]
      axis.scatter(origin[horizontal], origin[vertical], color=color, s=16)
      intersections = sample.result.plume_intersection_t_m
      ray_intersection = None if intersections is None else intersections[ray_index]
      if ray_intersection is not None:
        t_enter, t_exit = ray_intersection
        direction = sample.request.ray_directions[ray_index]
        axis.plot(
          (
            origin[horizontal] + t_enter * direction[horizontal],
            origin[horizontal] + t_exit * direction[horizontal],
          ),
          (
            origin[vertical] + t_enter * direction[vertical],
            origin[vertical] + t_exit * direction[vertical],
          ),
          color="#d97706",
          linewidth=3.0,
        )
      ####
    ####
    axis.set_xlabel(f"{('x', 'y', 'z')[horizontal]} [m]")
    axis.set_ylabel(f"{('x', 'y', 'z')[vertical]} [m]")
    axis.set_title(plane)
    axis.set_aspect("equal", adjustable="datalim")
    axis.grid(True, alpha=0.2)
  ####
  figure.suptitle(
    f"Requested ray intervals at t={sample.state.time_s:g} s · "
    f"ray frame: {sample.request.ray_frame_id}"
  )
  return _save_figure(plt, figure, path)
####


def _render_snapshot_spectra(
  sample: MissionRayTransferSample,
  ray_indices: tuple[int, ...],
  path: Path,
) -> Path:
  plt, _np = _matplotlib()
  figure, axes = plt.subplots(3, 1, figsize=(8.5, 9.0), sharex=True)
  wavelengths_um = tuple(value * 1.0e6 for value in sample.request.wavelengths_m)
  colors = plt.get_cmap("tab10")
  markers = ("o", "s", "^", "v", "D", "P", "X", "<", ">", "*")
  quantities = (
    (
      "source_spectral_radiance",
      "Source spectral radiance [W m⁻² sr⁻¹ m⁻¹]",
      lambda ray_index, wavelength_index: sample.result.source_spectral_radiance[
        ray_index
      ][wavelength_index],
    ),
    (
      "background_transmittance",
      "Background transmittance [1]",
      lambda ray_index, wavelength_index: sample.result.background_transmittance[
        ray_index
      ][wavelength_index],
    ),
    (
      "optical_depth",
      "Optical depth [1]",
      lambda ray_index, wavelength_index: (
        None
        if sample.result.optical_depth is None
        else sample.result.optical_depth[ray_index][wavelength_index]
      ),
    ),
  )
  for color_index, ray_index in enumerate(ray_indices):
    valid_indices = tuple(
      wavelength_index
      for wavelength_index, valid in enumerate(sample.result.validity_mask[ray_index])
      if valid
    )
    if not valid_indices:
      continue
    ####
    for axis, (quantity_id, label, value_at) in zip(axes, quantities, strict=True):
      if quantity_id == "optical_depth" and sample.result.optical_depth is None:
        continue
      ####
      axis.scatter(
        tuple(wavelengths_um[index] for index in valid_indices),
        tuple(value_at(ray_index, index) for index in valid_indices),
        color=colors(color_index % 10),
        marker=markers[color_index % len(markers)],
        edgecolors="#172033",
        linewidths=0.35,
        alpha=0.72,
        label=f"ray {ray_index}",
      )
      axis.set_ylabel(label)
      axis.grid(True, alpha=0.2)
    ####
  ####
  if sample.result.optical_depth is None:
    axes[2].text(
      0.5,
      0.5,
      "Optical depth not supplied by this result",
      ha="center",
      va="center",
      transform=axes[2].transAxes,
    )
  elif not any(
    sample.result.validity_mask[ray_index][wavelength_index]
    for ray_index in ray_indices
    for wavelength_index in range(len(wavelengths_um))
  ):
    axes[0].text(
      0.5,
      0.5,
      "No valid selected ray samples",
      ha="center",
      va="center",
      transform=axes[0].transAxes,
    )
  ####
  for axis in axes:
    axis.legend(loc="best", fontsize="small") if axis.collections else None
  ####
  axes[0].set_title(f"Exact ray-transfer samples at t={sample.state.time_s:g} s")
  axes[-1].set_xlabel("Exact wavelength samples [μm]")
  return _save_figure(plt, figure, path)
####


def _render_time_heatmap(
  timeline: MissionRayTransferTimeline,
  wavelength_index: int,
  ray_indices: tuple[int, ...],
  path: Path,
) -> Path:
  plt, np = _matplotlib()
  matrix = np.full((len(ray_indices), len(timeline.samples)), np.nan, dtype=float)
  valid_values: list[float] = []
  for time_index, sample in enumerate(timeline.samples):
    for row_index, ray_index in enumerate(ray_indices):
      if sample.result.validity_mask[ray_index][wavelength_index]:
        value = sample.result.source_spectral_radiance[ray_index][wavelength_index]
        matrix[row_index, time_index] = value
        valid_values.append(value)
      ####
    ####
  ####
  figure, axis = plt.subplots(figsize=(min(20.0, max(7.0, 0.45 * len(timeline.samples))), 5.0))
  colormap = plt.get_cmap("magma").copy()
  colormap.set_bad("#cbd5e1")
  if valid_values:
    lower = min(valid_values)
    upper = max(valid_values)
    margin = (
      max(abs(lower), 1.0) * 0.05
      if upper == lower
      else (upper - lower) * 0.02
    )
    vmin = lower - margin
    vmax = upper + margin
  else:
    vmin, vmax = 0.0, 1.0
  ####
  image = axis.imshow(
    np.ma.masked_invalid(matrix),
    origin="lower",
    aspect="auto",
    interpolation="nearest",
    cmap=colormap,
    vmin=vmin,
    vmax=vmax,
  )
  tick_indices = tuple(
    sorted(
      set(
        int(index)
        for index in np.linspace(
          0,
          len(timeline.times_s) - 1,
          num=min(12, len(timeline.times_s)),
        )
      )
    )
  )
  axis.set_xticks(
    tick_indices,
    tuple(f"{timeline.times_s[index]:g}" for index in tick_indices),
  )
  axis.set_yticks(tuple(range(len(ray_indices))), tuple(str(index) for index in ray_indices))
  axis.set_xlabel("Exact mission sample time [s]")
  axis.set_ylabel("Caller-stable ray index")
  axis.set_title(
    "Spectral radiance at exact mission samples\n"
    f"λ={timeline.wavelengths_m[wavelength_index] * 1.0e6:g} μm"
  )
  figure.colorbar(image, ax=axis, label="Spectral radiance [W m⁻² sr⁻¹ m⁻¹]")
  return _save_figure(plt, figure, path)
####


def _render_source_trajectory(timeline: MissionRayTransferTimeline, path: Path) -> Path:
  plt, _ = _matplotlib()
  positions = tuple(sample.state.source_pose.translation_m for sample in timeline.samples)
  figure, axes = plt.subplots(
    1, 3, figsize=(13.0, 4.4), constrained_layout=True
  )
  projections = ((0, 1, "XY"), (0, 2, "XZ"), (1, 2, "YZ"))
  scatter = None
  for axis, (horizontal, vertical, plane) in zip(axes, projections, strict=True):
    scatter = axis.scatter(
      tuple(position[horizontal] for position in positions),
      tuple(position[vertical] for position in positions),
      c=timeline.times_s,
      cmap="viridis",
      s=32,
      edgecolors="#172033",
      linewidths=0.35,
    )
    axis.set_xlabel(f"{('x', 'y', 'z')[horizontal]} [m]")
    axis.set_ylabel(f"{('x', 'y', 'z')[vertical]} [m]")
    axis.set_title(plane)
    axis.set_aspect("equal", adjustable="datalim")
    axis.grid(True, alpha=0.2)
  ####
  if scatter is not None:
    figure.colorbar(scatter, ax=axes.tolist(), label="Mission time [s]")
  ####
  figure.suptitle(
    "Exact sampled source positions · "
    f"position frame: {timeline.samples[0].state.source_pose.frame_id}"
  )
  return _save_figure(plt, figure, path)
####


def _write_samples_csv(timeline: MissionRayTransferTimeline, path: Path) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  fields = (
    "time_s", "source_result_id", "snapshot_id", "request_digest_sha256",
    "mission_state_digest_sha256", "dynamic_state_digest_sha256",
    "ambient_state_digest_sha256", "source_position_frame_id",
    "source_x_m", "source_y_m", "source_z_m", "ray_frame_id", "ray_index",
    "ray_origin_x_m", "ray_origin_y_m", "ray_origin_z_m", "ray_direction_x",
    "ray_direction_y", "ray_direction_z", "ray_t_min_m", "ray_t_max_m",
    "wavelength_index", "wavelength_m", "source_spectral_radiance_W_m2_sr_m",
    "background_transmittance", "optical_depth", "valid", "status", "hit",
    "plume_intersection_t_enter_m", "plume_intersection_t_exit_m",
  )
  with path.open("w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for sample in timeline.samples:
      for ray_index in range(len(sample.request.ray_origins_m)):
        for wavelength_index in range(len(sample.request.wavelengths_m)):
          query = sample.query_at(ray_index, wavelength_index)
          interval = query.plume_intersection_t_m
          writer.writerow({
            "time_s": query.time_s,
            "source_result_id": query.source_result_id,
            "snapshot_id": query.snapshot_id,
            "request_digest_sha256": query.request_digest_sha256,
            "mission_state_digest_sha256": query.mission_state_digest_sha256,
            "dynamic_state_digest_sha256": query.dynamic_state_digest_sha256,
            "ambient_state_digest_sha256": query.ambient_state_digest_sha256,
            "source_position_frame_id": query.source_position_frame_id,
            "source_x_m": query.source_position_m[0],
            "source_y_m": query.source_position_m[1],
            "source_z_m": query.source_position_m[2],
            "ray_frame_id": query.ray_frame_id,
            "ray_index": query.ray_index,
            "ray_origin_x_m": query.ray_origin_m[0],
            "ray_origin_y_m": query.ray_origin_m[1],
            "ray_origin_z_m": query.ray_origin_m[2],
            "ray_direction_x": query.ray_direction[0],
            "ray_direction_y": query.ray_direction[1],
            "ray_direction_z": query.ray_direction[2],
            "ray_t_min_m": query.ray_interval_m[0],
            "ray_t_max_m": query.ray_interval_m[1],
            "wavelength_index": query.wavelength_index,
            "wavelength_m": query.wavelength_m,
            "source_spectral_radiance_W_m2_sr_m": query.spectral_radiance_W_m2_sr_m,
            "background_transmittance": query.background_transmittance,
            "optical_depth": query.optical_depth,
            "valid": query.valid,
            "status": query.status.code.value,
            "hit": query.hit,
            "plume_intersection_t_enter_m": None if interval is None else interval[0],
            "plume_intersection_t_exit_m": None if interval is None else interval[1],
          })
        ####
      ####
    ####
  ####
  return path
####


def _write_source_payload(timeline: MissionRayTransferTimeline, path: Path) -> Path:
  samples = []
  for sample in timeline.samples:
    state = sample.state
    samples.append({
      "state": {
        "time_s": state.time_s,
        "source_pose": state.source_pose.model_dump(mode="json"),
        "geopotential_altitude_m": state.geopotential_altitude_m,
        "throttle_fraction": state.throttle_fraction,
        "remaining_propellant_mass_kg": state.remaining_propellant_mass_kg,
        "operating_point_id": state.operating_point_id,
        "dynamic_state": _plain(state.dynamic_state),
        "ambient_state": _plain(state.ambient_state),
      },
      "mission_state_digest_sha256": mission_state_digest_sha256(state),
      "request": sample.request.model_dump(mode="json"),
      "result": sample.result.model_dump(mode="json"),
    })
  ####
  return _write_json(path, {"schema": MISSION_RAY_TRANSFER_GALLERY_SCHEMA, "samples": samples})
####


def _write_index_html(
  timeline: MissionRayTransferTimeline,
  frames: Sequence[Mapping[str, Any]],
  output_path: Path,
) -> Path:
  payload = json.dumps(list(frames), ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
  options = "".join(
    f'<option value="{index}">t = {html.escape(str(frame["time_s"]))} s</option>'
    for index, frame in enumerate(frames)
  )
  document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mission ray-transfer gallery</title>
  <style>
    body {{ font: 16px system-ui, sans-serif; margin: 2rem; color: #172033; }}
    .views {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 1rem; }}
    img {{ width: 100%; height: auto; border: 1px solid #cbd5e1; }}
    .note {{ background: #f1f5f9; padding: 0.8rem; }}
    code {{ overflow-wrap: anywhere; }}
  </style>
</head>
<body>
  <h1>Mission ray-transfer gallery</h1>
  <p>Exact mission samples only. Radiance values and ray geometry are not interpolated. This offline gallery uses local files only.</p>
  <p>Source trajectory frame: <code>{html.escape(timeline.samples[0].state.source_pose.frame_id)}</code>.
     Ray-query frame: <code>{html.escape(timeline.samples[0].request.ray_frame_id)}</code>.
     The two views remain separate; no frame transform is inferred.</p>
  <label for="sample">Mission sample</label>
  <select id="sample">{options}</select>
  <p id="lineage"></p>
  <div class="views">
    <section><h2>Requested ray intervals</h2><img id="geometry" alt="Requested ray interval geometry"></section>
    <section><h2>Exact spectral radiance samples</h2><img id="spectra" alt="Spectral radiance by ray and wavelength"></section>
  </div>
  <h2>Radiance across the trajectory</h2>
  <img src="ray_radiance_time_heatmap.png" alt="Exact ray radiance samples over mission time">
  <h2>Source trajectory</h2>
  <img src="source_trajectory.png" alt="Mission source trajectory in its declared frame">
  <p class="note">Invalid samples are masked. Spectral radiance, background transmittance, and optional optical depth remain separate. This gallery is diagnostic and does not establish physical validation.</p>
  <script>
    const frames = {payload};
    const selector = document.getElementById('sample');
    function selectFrame() {{
      const frame = frames[Number(selector.value)];
      document.getElementById('geometry').src = frame.geometry_path;
      document.getElementById('spectra').src = frame.spectra_path;
      document.getElementById('lineage').textContent =
        `t=${{frame.time_s}} s · result ${{frame.result_id}} · snapshot ${{frame.snapshot_id}} · state ${{frame.state_digest}}`;
    }}
    selector.addEventListener('change', selectFrame);
    selectFrame();
  </script>
</body>
</html>
"""
  output_path.write_text(document, encoding="utf-8")
  return output_path
####


def render_mission_ray_transfer_gallery(
  timeline: MissionRayTransferTimeline,
  output_dir: str | Path,
  *,
  wavelength_index: int = 0,
  ray_indices: Sequence[int] | None = None,
) -> MissionRayTransferGalleryManifest:
  """Render exact trajectory-linked ray views without temporal interpolation."""

  if not isinstance(timeline, MissionRayTransferTimeline):
    raise TypeError("timeline must be MissionRayTransferTimeline")
  ####
  if isinstance(wavelength_index, bool) or not isinstance(wavelength_index, int):
    raise TypeError("wavelength_index must be an integer")
  ####
  if not 0 <= wavelength_index < len(timeline.wavelengths_m):
    raise ValueError("wavelength_index is outside the exact timeline axis")
  ####
  ray_count = len(timeline.samples[0].request.ray_origins_m)
  if ray_indices is None:
    selected_ray_indices = tuple(range(ray_count))
  else:
    if isinstance(ray_indices, (str, bytes)):
      raise TypeError("ray_indices must be an integer sequence")
    ####
    selected_ray_indices = tuple(ray_indices)
  ####
  if not selected_ray_indices:
    raise ValueError("ray_indices must contain at least one ray")
  ####
  if any(
    isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < ray_count
    for index in selected_ray_indices
  ):
    raise ValueError("ray_indices must select exact indices from the timeline ray layout")
  ####
  if len(set(selected_ray_indices)) != len(selected_ray_indices):
    raise ValueError("ray_indices must be unique")
  ####

  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  rendered: list[tuple[Path, str, str]] = []
  frames: list[dict[str, Any]] = []
  for sample_index, sample in enumerate(timeline.samples):
    geometry_path = _render_ray_geometry(
      sample,
      output / f"ray_geometry_t{sample_index:04d}.png",
    )
    spectra_path = _render_snapshot_spectra(
      sample,
      selected_ray_indices,
      output / f"ray_spectra_t{sample_index:04d}.png",
    )
    rendered.extend((
      (geometry_path, f"ray-geometry-{sample_index:04d}", "image/png"),
      (spectra_path, f"ray-spectra-{sample_index:04d}", "image/png"),
    ))
    frames.append({
      "time_s": sample.state.time_s,
      "result_id": sample.result.metadata.result_id,
      "snapshot_id": sample.result.metadata.snapshot.snapshot_id,
      "state_digest": mission_state_digest_sha256(sample.state),
      "geometry_path": geometry_path.name,
      "spectra_path": spectra_path.name,
    })
  ####

  heatmap_path = _render_time_heatmap(
    timeline,
    wavelength_index,
    selected_ray_indices,
    output / "ray_radiance_time_heatmap.png",
  )
  trajectory_path = _render_source_trajectory(
    timeline,
    output / "source_trajectory.png",
  )
  csv_path = _write_samples_csv(timeline, output / "ray_transfer_samples.csv")
  source_path = _write_source_payload(timeline, output / "mission_ray_transfer_source.json")
  spec_path = _write_json(output / "visualization_spec.json", {
    "schema": MISSION_RAY_TRANSFER_GALLERY_SCHEMA,
    "times_s": list(timeline.times_s),
    "wavelengths_m": list(timeline.wavelengths_m),
    "selected_wavelength_index": wavelength_index,
    "selected_wavelength_m": timeline.wavelengths_m[wavelength_index],
    "selected_ray_indices": list(selected_ray_indices),
    "time_heatmap_columns": "exact_sample_indices_with_time_tick_labels",
    "spectral_view": "exact_wavelength_points_without_line_interpolation",
    "source_position_frame_id": timeline.samples[0].state.source_pose.frame_id,
    "ray_frame_id": timeline.samples[0].request.ray_frame_id,
  })
  index_path = _write_index_html(timeline, frames, output / "index.html")
  rendered.extend((
    (heatmap_path, "ray-radiance-time-heatmap", "image/png"),
    (trajectory_path, "source-trajectory", "image/png"),
    (csv_path, "ray-transfer-samples", "text/csv"),
    (source_path, "exact-source-requests-results", "application/json"),
    (spec_path, "visualization-spec", "application/json"),
    (index_path, "interactive-index", "text/html"),
  ))
  artifacts = tuple(
    _artifact(path, output, view_id, mime_type)
    for path, view_id, mime_type in rendered
  )
  manifest = MissionRayTransferGalleryManifest(
    schema=MISSION_RAY_TRANSFER_GALLERY_SCHEMA,
    product="mission-time-spectral-ray-transfer",
    source_position_frame_id=timeline.samples[0].state.source_pose.frame_id,
    ray_frame_id=timeline.samples[0].request.ray_frame_id,
    times_s=timeline.times_s,
    wavelengths_m=timeline.wavelengths_m,
    selected_wavelength_index=wavelength_index,
    selected_ray_indices=selected_ray_indices,
    source_result_ids=tuple(sample.result.metadata.result_id for sample in timeline.samples),
    snapshot_ids=tuple(sample.result.metadata.snapshot.snapshot_id for sample in timeline.samples),
    request_digests_sha256=tuple(
      sample.result.metadata.request_digest_sha256 for sample in timeline.samples
    ),
    mission_state_digests_sha256=tuple(
      mission_state_digest_sha256(sample.state) for sample in timeline.samples
    ),
    artifacts=artifacts,
    guardrails=(
      "mission_time_samples_are_exact_no_temporal_interpolation",
      "spectral_points_are_exact_no_wavelength_interpolation",
      "ray_indices_are_caller_stable_slots_not_inferred_physical_identifiers",
      "invalid_radiance_samples_are_masked_not_zero_filled",
      "source_trajectory_and_ray_geometry_remain_in_separate_declared_frames",
      "ray_radiance_transmittance_and_optical_depth_are_separate_quantities",
      "gallery_is_diagnostic_and_does_not_establish_external_physical_validation",
    ),
    manifest_path=output / "gallery_manifest.json",
  )
  manifest.manifest_path.write_text(manifest.canonical_json(), encoding="utf-8")
  return manifest
####
