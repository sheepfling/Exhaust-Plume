#!/usr/bin/env python3
"""Digitize the Mach-2, beta=2 centerline pressure curve in NASA-TM-84521.

The output is a derivative of a plotted scan, never the original probe samples.
The fixed crop and axis ticks make this one figure trace reproducible.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import TypedDict

import numpy as np
from PIL import Image
from scipy import ndimage, signal


SOURCE_PDF_SHA256 = "f326d127617fada7f86680c0b58e4a1adc921b3135e8ccf6784413b8adf7f5c4"
SOURCE_PAGE_RENDER_SHA256 = "3c9de8c911b756cf564ffed6349598a772159c9d5ff699ce907386cc9207113a"
SOURCE_PDF_URL = "https://ntrs.nasa.gov/api/citations/19820025274/downloads/19820025274.pdf"
SOURCE_RECORD_URL = "https://ntrs.nasa.gov/citations/19820025274"
EXPECTED_CROP_SIZE = (1210, 790)
DEFAULT_RELATIVE_DIR = Path(
    "docs/validation/supplements/nasa_tm_84521_mach2_beta2_centerline_v1"
)


class _Extremum(TypedDict):
  extremum_id: str
  kind: str
  x_over_d: float
  p_over_pa: float
  prominence_over_pa: float
  x_digitization_uncertainty_over_d: float
  p_digitization_uncertainty_over_pa: float
  trace_smoothing_width_px: int
  minimum_prominence_over_pa: float
  smoothing_sensitivity_x_over_d: float | None
  smoothing_sensitivity_p_over_pa: float | None
####


class _Trace(TypedDict):
  profile_rows: list[dict[str, float]]
  extrema_rows: list[_Extremum]
  metadata: dict[str, object]
####


def _sensitivity(value: float | None) -> float:
  if value is None:
    raise ValueError("missing smoothing test for the first peak or minimum")
  ####
  return value
####


def _sha256(path: Path) -> str:
  digest = hashlib.sha256()
  with path.open("rb") as stream:
    for block in iter(lambda: stream.read(1024 * 1024), b""):
      digest.update(block)
    ####
  ####
  return digest.hexdigest()
####


def _centers(mask: np.ndarray, threshold: int, lower: int, upper: int) -> list[float]:
  indices = np.flatnonzero(mask >= threshold)
  groups: list[list[int]] = []
  for index in indices:
    if not groups or index > groups[-1][-1] + 1:
      groups.append([int(index)])
    else:
      groups[-1].append(int(index))
    ####
  ####
  return [
      float(np.mean(group))
      for group in groups
      if lower <= float(np.mean(group)) <= upper
  ]
####


def digitize(plot_path: Path, sample_step: float, source_pdf_path: Path | None) -> _Trace:
  gray = np.asarray(Image.open(plot_path).convert("L"))
  if gray.shape[::-1] != EXPECTED_CROP_SIZE:
    raise ValueError(
        f"plot crop must be {EXPECTED_CROP_SIZE[0]}x{EXPECTED_CROP_SIZE[1]} pixels; "
        f"got {gray.shape[1]}x{gray.shape[0]}"
    )
  ####

  x_tick_centers = _centers(
      (gray[737:760, :] < 100).sum(axis=0), 12, 90, 1185
  )
  if len(x_tick_centers) != 36:
    raise ValueError(f"expected 36 integer x/d ticks, found {len(x_tick_centers)}")
  ####
  # The first two ticks are upstream of the exit. The printed 0, 5, ...,
  # 30 are under ticks 2, 7, ..., 32 (zero based). Fitting spacings alone
  # cannot identify an origin offset. Check independent label positions.
  x_tick_values = np.arange(-2., 34.)
  labelled = {0: 160, 5: 315, 10: 469, 15: 622, 20: 773, 25: 926, 30: 1080}
  x_slope, x_intercept = np.polyfit(x_tick_values, x_tick_centers, 1)
  for label, center in labelled.items():
    if abs(x_intercept+x_slope*label-center) > 6:
      raise ValueError(f"x/d = {label} does not align with the printed label")
    ####
  ####
  x_axis_fit_rmse_px = float(
      np.sqrt(np.mean((np.asarray(x_tick_centers) - (x_intercept + x_slope * x_tick_values)) ** 2))
  )

  y_tick_centers = _centers(
      (gray[:, 58:88] < 100).sum(axis=1), 14, 35, 775
  )
  if len(y_tick_centers) != 11:
    raise ValueError(f"expected 11 pressure ticks, found {len(y_tick_centers)}")
  ####
  pressure_tick_values = np.linspace(2.0, 0.0, 11)
  y_slope, y_intercept = np.polyfit(pressure_tick_values, y_tick_centers, 1)
  pressure_axis_fit_rmse_px = float(
      np.sqrt(
          np.mean(
              (
                  np.asarray(y_tick_centers)
                  - (y_intercept + y_slope * pressure_tick_values)
              )
              ** 2
          )
      )
  )
  if x_slope <= 0.0 or y_slope >= 0.0:
    raise ValueError("axis calibration has an unexpected orientation")
  ####

  roi_left, roi_top = 145, 40
  roi_right, roi_bottom = 1145, 710
  roi = gray[roi_top:roi_bottom, roi_left:roi_right] < 130
  labels, _ = ndimage.label(roi, structure=np.ones((3, 3), dtype=np.uint8))
  anchor_x, anchor_y = 170, 210
  component = int(labels[anchor_y - roi_top, anchor_x - roi_left])
  if component == 0:
    raise ValueError("the expected pressure trace is not connected at its anchor")
  ####

  trace_columns: list[float] = []
  trace_rows: list[float] = []
  trace_column_span: list[int] = []
  for pixel_x in range(roi_left, roi_right):
    rows = np.flatnonzero(labels[:, pixel_x - roi_left] == component) + roi_top
    if len(rows) == 0:
      continue
    ####
    trace_columns.append(float(pixel_x))
    trace_rows.append(float(np.median(rows)))
    trace_column_span.append(int(rows.max() - rows.min()))
  ####

  x_pixels = np.asarray(trace_columns)
  y_pixels = np.asarray(trace_rows)
  column_spans = np.asarray(trace_column_span)
  if len(x_pixels) < 800 or np.any(np.diff(x_pixels) != 1.0):
    raise ValueError("pressure trace coverage is incomplete or has a non-unit gap")
  ####

  x_over_d = (x_pixels - x_intercept) / x_slope
  p_over_pa = (y_pixels - y_intercept) / y_slope
  x_uncertainty = 1.5 / x_slope
  p_uncertainty = 1.5 / abs(y_slope)

  sample_start = max(0., np.ceil(x_over_d[0] / sample_step) * sample_step)
  sample_stop = np.floor(x_over_d[-1] / sample_step) * sample_step
  sample_x = np.arange(sample_start, sample_stop + sample_step / 2.0, sample_step)
  sample_y = np.interp(sample_x, x_over_d, p_over_pa)
  sample_span = np.interp(sample_x, x_over_d, column_spans)

  profile_rows: list[dict[str, float]] = [
      {
          "x_over_d": float(x),
          "p_over_pa": float(p),
          "x_digitization_uncertainty_over_d": float(x_uncertainty),
          "p_digitization_uncertainty_over_pa": float(p_uncertainty),
          "trace_column_span_px": float(span),
          "near_vertical_trace": bool(span > 8.0),
      }
      for x, p, span in zip(sample_x, sample_y, sample_span, strict=True)
  ]

  smooth_pressure = np.convolve(p_over_pa, np.ones(7) / 7.0, mode="same")
  extrema_rows: list[_Extremum] = []
  for kind, values in (("maximum", smooth_pressure), ("minimum", -smooth_pressure)):
    peak_indices, peak_properties = signal.find_peaks(
        values, prominence=0.08, distance=20
    )
    for index, prominence in zip(
        peak_indices, peak_properties["prominences"], strict=True
    ):
      x_value = float(x_over_d[index])
      if x_value < 0.7 or x_value > 28.0:
        continue
      ####
      extrema_rows.append(
          {
              "extremum_id": f"{kind}-{len(extrema_rows) + 1:02d}",
              "kind": kind,
              "x_over_d": x_value,
              "p_over_pa": float(p_over_pa[index]),
              "prominence_over_pa": float(prominence),
              "x_digitization_uncertainty_over_d": float(x_uncertainty),
              "p_digitization_uncertainty_over_pa": float(p_uncertainty),
              "trace_smoothing_width_px": 7,
              "minimum_prominence_over_pa": 0.08,
              "smoothing_sensitivity_x_over_d": None,
              "smoothing_sensitivity_p_over_pa": None,
          }
      )
    ####
  ####
  extrema_rows.sort(key=lambda row: float(row["x_over_d"]))
  for index, row in enumerate(extrema_rows, start=1):
    row["extremum_id"] = f"extremum-{index:02d}"
  ####

  first_peak = next(
      row
      for row in extrema_rows
      if row["kind"] == "maximum" and float(row["x_over_d"]) >= 1.0
  )
  peak_x = float(first_peak["x_over_d"])
  first_post_peak_minimum = next(
      row
      for row in extrema_rows
      if row["kind"] == "minimum" and float(row["x_over_d"]) > peak_x
  )

  smoothing_sensitivity: dict[str, dict[str, list[float]]] = {
      "maximum": {"x_over_d": [], "p_over_pa": []},
      "minimum": {"x_over_d": [], "p_over_pa": []},
  }
  for width in (5, 7, 9):
    filtered = np.convolve(p_over_pa, np.ones(width) / width, mode="same")
    local_maxima, _ = signal.find_peaks(filtered, prominence=0.5, distance=20)
    local_minima, _ = signal.find_peaks(-filtered, prominence=0.5, distance=20)
    max_index = next(index for index in local_maxima if x_over_d[index] >= 1.0)
    min_index = next(
        index for index in local_minima if x_over_d[index] > x_over_d[max_index]
    )
    for kind, index in (("maximum", max_index), ("minimum", min_index)):
      smoothing_sensitivity[kind]["x_over_d"].append(float(x_over_d[index]))
      smoothing_sensitivity[kind]["p_over_pa"].append(float(p_over_pa[index]))
    ####
  ####

  for kind, row in (("maximum", first_peak), ("minimum", first_post_peak_minimum)):
    xs = smoothing_sensitivity[kind]["x_over_d"]
    ps = smoothing_sensitivity[kind]["p_over_pa"]
    row["smoothing_sensitivity_x_over_d"] = max(
        abs(float(value) - float(row["x_over_d"])) for value in xs
    )
    row["smoothing_sensitivity_p_over_pa"] = max(
        abs(float(value) - float(row["p_over_pa"])) for value in ps
    )
  ####
  source_pdf_sha = (
      _sha256(source_pdf_path) if source_pdf_path is not None else SOURCE_PDF_SHA256
  )
  if source_pdf_sha != SOURCE_PDF_SHA256:
    raise ValueError("the supplied PDF does not match the recorded NASA source digest")
  ####

  return {
      "profile_rows": profile_rows,
      "extrema_rows": extrema_rows,
      "metadata": {
          "schema_id": "nasa-tm-84521-plot-digitization-v1",
          "status": "plot-digitized-candidate",
          "claim_status": "diagnostic-only",
          "source_title": "Measurements of Mean Static Pressure and Far-Field Acoustics of Shock-Containing Supersonic Jets",
          "authors": ["Thomas D. Norum", "John M. Seiner"],
          "report_id": "NASA-TM-84521",
          "source_record_url": SOURCE_RECORD_URL,
          "source_pdf_url": SOURCE_PDF_URL,
          "source_pdf_sha256": source_pdf_sha,
          "source_pdf_page_index_zero_based": 31,
          "source_printed_page": 28,
          "source_curve": {
              "nozzle": "Mach 2.0 contoured nozzle without tab",
              "shock_parameter_beta": 2.0,
              "probe_offset_y_over_d": 0.0,
              "measured_quantity": "mean static pressure ratio p/p_a",
              "abscissa": "distance from nozzle exit x/d",
          },
          "gas_mapping_assumption": {
              "gamma": 1.4,
              "fully_expanded_mach": float(np.sqrt(1.0 + 2.0**2)),
              "design_nozzle_exit_mach": 2.0,
              "exit_to_ambient_static_pressure_ratio": float(
                  ((1.0 + 0.2 * (1.0 + 2.0**2)) / (1.0 + 0.2 * 2.0**2)) ** 3.5
              ),
              "note": "Perfect-gas mapping of the report's beta=sqrt(M_j^2-1) to a uniform Mach-2 exit state; this is a model-input assumption, not a measured nozzle-exit profile.",
          },
          "axis_calibration": {
              "x_tick_values": [-2, 33],
              "printed_x_labels_approx_px": {str(k): v for k, v in labelled.items()},
              "x_pixel_intercept_for_x_over_d_zero": float(x_intercept),
              "x_pixels_per_diameter": float(x_slope),
              "y_pixel_intercept_for_pressure_ratio_zero": float(y_intercept),
              "y_pixels_per_pressure_ratio": float(y_slope),
              "x_tick_fit_rmse_px": x_axis_fit_rmse_px,
              "pressure_tick_fit_rmse_px": pressure_axis_fit_rmse_px,
              "x_tick_count": len(x_tick_centers),
              "pressure_tick_count": len(y_tick_centers),
          },
          "source_page_render": {
              "tool": "pdftoppm",
              "raster_resolution_dpi": 180,
              "page_number_one_based": 32,
              "crop_pixels_on_rendered_page": [170, 620, 1380, 1410],
              "rendered_page_sha256": SOURCE_PAGE_RENDER_SHA256,
              "crop_dimensions_pixels": list(EXPECTED_CROP_SIZE),
          },
          "digitization": {
              "method": "8-connected dark trace component, per-column median centerline, seven-pixel moving-average extrema detector",
              "threshold_grayscale_below": 130,
              "sample_step_x_over_d": sample_step,
              "profile_sample_count": len(profile_rows),
              "profile_domain_x_over_d": [float(sample_x[0]), float(sample_x[-1])],
              "digitization_uncertainty_x_over_d": float(x_uncertainty),
              "digitization_uncertainty_p_over_pa": float(p_uncertainty),
              "near_vertical_trace_flag_threshold_px": 8.0,
              "crop_sha256": _sha256(plot_path),
          },
          "reported_measurement_limits": {
              "traverse_increment_mm": [1.0, 2.0],
              "probe_position_accuracy_mm": 0.03,
              "transducer_accuracy_percent": 0.2,
              "reported_data_scatter_percent": 0.2,
              "probe_recovery_error_percent_below": 1.0,
              "recovery_error_mach_range": [1.45, 2.5],
          },
          "first_centerline_peak_proxy": {
              "x_over_d": float(first_peak["x_over_d"]),
              "p_over_pa": float(first_peak["p_over_pa"]),
              "x_uncertainty_over_d": max(
                  float(x_uncertainty),
                  _sensitivity(first_peak["smoothing_sensitivity_x_over_d"]),
              ),
              "p_uncertainty_over_pa": max(
                  float(p_uncertainty),
                  _sensitivity(first_peak["smoothing_sensitivity_p_over_pa"]),
              ),
              "operator": "first prominent local maximum of the plotted axial centerline static-pressure trace at x/d >= 1",
              "interpretation": "pressure-peak proxy for the first compression/shock location; not an exact measured shock-front coordinate",
          },
          "first_post_peak_pressure_minimum": {
              "x_over_d": float(first_post_peak_minimum["x_over_d"]),
              "p_over_pa": float(first_post_peak_minimum["p_over_pa"]),
              "x_uncertainty_over_d": max(
                  float(x_uncertainty),
                  _sensitivity(first_post_peak_minimum["smoothing_sensitivity_x_over_d"]),
              ),
              "p_uncertainty_over_pa": max(
                  float(p_uncertainty),
                  _sensitivity(first_post_peak_minimum["smoothing_sensitivity_p_over_pa"]),
              ),
              "operator": "first prominent local minimum following the first prominent pressure maximum",
          },
          "extrema_smoothing_sensitivity": {
              "filter_widths_px": [5, 7, 9],
              "first_peak": smoothing_sensitivity["maximum"],
              "first_post_peak_minimum": smoothing_sensitivity["minimum"],
          },
          "limitations": [
              "The report publishes a plotted curve, not the original indexed probe samples.",
              "The CSV is plot-digitized and must not be represented as raw measurements.",
              "The beta-to-exit-state mapping assumes calorically perfect air and a uniform Mach-2 nozzle exit.",
              "One selected curve cannot establish held-out validation or a general product claim.",
              "The plotted pressure peak is only a geometric feature proxy; pressure amplitude remains a separate comparison.",
              "This datum does not provide a shock-boundary map, full two-dimensional flow field, rocket chemistry, radiation, ray, or FPA evidence.",
          ],
      },
  }
####


def main() -> int:
  repository = Path(__file__).resolve().parents[1]
  default_dir = repository / DEFAULT_RELATIVE_DIR
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
      "--plot-image",
      type=Path,
      default=default_dir / "plot_crop_printed_page_28.png",
  )
  parser.add_argument(
      "--source-pdf",
      type=Path,
      help="optional local report PDF; if supplied, its SHA-256 must match NASA NTRS",
  )
  parser.add_argument("--output-dir", type=Path, default=default_dir)
  parser.add_argument("--sample-step", type=float, default=0.1)
  args = parser.parse_args()
  if args.sample_step <= 0.0:
    parser.error("--sample-step must be positive")
  ####

  output = digitize(args.plot_image, args.sample_step, args.source_pdf)
  args.output_dir.mkdir(parents=True, exist_ok=True)
  profile_path = args.output_dir / "centerline_pressure_profile.csv"
  extrema_path = args.output_dir / "pressure_extrema.csv"
  metadata_path = args.output_dir / "digitization_metadata.json"
  with profile_path.open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(output["profile_rows"][0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(output["profile_rows"])
  ####
  with extrema_path.open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(output["extrema_rows"][0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(output["extrema_rows"])
  ####
  metadata_path.write_text(
      json.dumps(output["metadata"], indent=2, ensure_ascii=False) + "\n",
      encoding="utf-8",
  )
  print(
      json.dumps(
          {
              "profile": str(profile_path),
              "profile_samples": len(output["profile_rows"]),
              "extrema": str(extrema_path),
              "extrema_count": len(output["extrema_rows"]),
              "first_peak_proxy": output["metadata"]["first_centerline_peak_proxy"],
              "metadata": str(metadata_path),
          },
          indent=2,
      )
  )
  return 0
####


if __name__ == "__main__":
  raise SystemExit(main())
####
