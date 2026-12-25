#!/usr/bin/env python3
"""Reproduce plot-derived WASP trajectory candidates from checked-in crops.

The extracted curves are digitization candidates, not original radar samples
or accepted validation evidence.  The source PDF and axis calibration are
bound in digitization_metadata.json.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PDF_SHA256 = "fe2f4515588d13b1c4420fc8446e9d4be18310026e0df9d68684fabb3b1012fa"
SOURCE_RECORD_URL = "https://ntrs.nasa.gov/citations/19680007625"
SOURCE_PDF_URL = "https://ntrs.nasa.gov/api/citations/19680007625/downloads/19680007625.pdf"
GRAY_THRESHOLD = 130
PIXEL_CENTER_BOUND = 2.5
OVERLAP_FLAG_PX = 5.0

FIGURES = (
    {
        "figure": 15,
        "quantity": "actual_altitude_vs_range",
        "filename": "figure_15_altitude_range.png",
        "sha256": "1ac6f44c631497e8667e44c565cce73d275c2c204ac320d874c09ac88f12374a",
        "shape": [655, 1330],
        "roi_xyxy": [284, 68, 1235, 540],
        "mask_rects": [
            [281, 63, 322, 70],
            [281, 181, 322, 188],
            [281, 301, 322, 308],
            [281, 420, 322, 427],
            [281, 540, 1235, 545],
            [277, 505, 284, 544],
            [397, 505, 404, 544],
            [516, 505, 523, 544],
            [636, 505, 643, 544],
            [755, 505, 762, 544],
            [874, 505, 881, 544],
            [993, 505, 1000, 544],
            [1113, 505, 1120, 544],
            [1232, 505, 1239, 544],
        ],
        "legend_xyxy": [960, 0, 1320, 125],
        "x_tick_pixels": [280, 400, 519, 639, 758, 877, 996, 1116, 1235],
        "x_tick_values": [0, 40, 80, 120, 160, 200, 240, 280, 320],
        "y_tick_pixels": [543, 423, 304, 184, 66],
        "y_tick_values": [0, 40, 80, 120, 160],
        "sample_start": 2,
        "sample_stop": 294,
        "sample_step": 2,
        "x_name": "range_nmi",
        "y_name": "altitude_nmi",
        "x_to_si": 1.852,
        "y_to_si": 1.852,
        "x_si_name": "range_km",
        "y_si_name": "altitude_km",
        "x_tick_unit": "nautical_mile",
        "y_tick_unit": "nautical_mile",
        "reported_measurement": "FPQ-6/FPS-16 radar-derived flight altitude versus range",
    },
    {
        "figure": 17,
        "quantity": "actual_velocity_vs_time",
        "filename": "figure_17_velocity_time.png",
        "sha256": "4c96f6935ecb9330c2335e7a085a6ee43533ad2533f91a26d39947d6efdfbbc1",
        "shape": [1170, 1640],
        "roi_xyxy": [375, 76, 1575, 1035],
        "legend_xyxy": [890, 870, 1550, 1000],
        "x_tick_pixels": [373, 495, 613, 733, 852, 972, 1092, 1211, 1331, 1450, 1569],
        "x_tick_values": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
        "y_tick_pixels": [1036, 917, 797, 678, 558, 438, 318, 198, 77],
        "y_tick_values": [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000],
        "sample_start": 1,
        "sample_stop": 95,
        "sample_step": 1,
        "x_name": "flight_time_s",
        "y_name": "velocity_ft_s",
        "x_to_si": 1.0,
        "y_to_si": 0.3048,
        "x_si_name": "flight_time_s",
        "y_si_name": "velocity_m_s",
        "x_tick_unit": "second",
        "y_tick_unit": "foot_per_second",
        "reported_measurement": "FPQ-6 radar-derived flight velocity versus time",
    },
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fit_axis(pixel_ticks: list[int], values: list[int]) -> dict[str, float]:
    slope, intercept = np.polyfit(np.asarray(pixel_ticks, dtype=float), np.asarray(values, dtype=float), 1)
    predicted_pixels = (np.asarray(values, dtype=float) - intercept) / slope
    residual_px = np.asarray(pixel_ticks, dtype=float) - predicted_pixels
    return {
        "value_per_pixel": float(slope),
        "value_intercept": float(intercept),
        "tick_fit_rmse_px": float(np.sqrt(np.mean(residual_px**2))),
    }


def extract_solid_flight_curve(spec: dict[str, object], root: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, object]]:
    image_path = root / "source_excerpts" / str(spec["filename"])
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f"cannot read source crop: {image_path}")
    if list(image.shape) != spec["shape"]:
        raise ValueError(f"unexpected crop dimensions for {image_path.name}: {image.shape}")
    crop_hash = sha256(image_path)
    if crop_hash != spec["sha256"]:
        raise ValueError(f"source crop digest mismatch for {image_path.name}")

    _, dark = cv2.threshold(image, GRAY_THRESHOLD, 255, cv2.THRESH_BINARY_INV)
    roi = np.zeros_like(dark)
    x0, y0, x1, y1 = spec["roi_xyxy"]
    roi[y0:y1, x0:x1] = 255
    lx0, ly0, lx1, ly1 = spec["legend_xyxy"]
    roi[ly0:ly1, lx0:lx1] = 0
    mask = cv2.bitwise_and(dark, roi)
    for rx0, ry0, rx1, ry1 in spec.get("mask_rects", []):
        mask[ry0:ry1, rx0:rx1] = 0

    component_count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if component_count <= 1:
        raise ValueError(f"no line components found in Figure {spec['figure']}")
    component_index = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    flight_component = labels == component_index
    area = int(stats[component_index, cv2.CC_STAT_AREA])
    if area < 1000:
        raise ValueError(f"largest line component is unexpectedly small in Figure {spec['figure']}: {area}")

    y_by_x = np.full(image.shape[1], np.nan, dtype=float)
    for x in range(x0, x1):
        rows = np.flatnonzero(flight_component[:, x])
        rows = rows[(rows > y0 + 2) & (rows < y1 - 2)]
        if rows.size:
            y_by_x[x] = float(np.median(rows))
    valid_x = np.flatnonzero(np.isfinite(y_by_x))
    if valid_x.size < 100:
        raise ValueError(f"flight trace is too short in Figure {spec['figure']}: {valid_x.size}")

    # The connected solid line is sampled at each pixel column; tiny scan gaps
    # are interpolated, while the crop and line-center bound remain explicit.
    all_x = np.arange(valid_x[0], valid_x[-1] + 1)
    all_y = np.interp(all_x, valid_x, y_by_x[valid_x])
    other_ys, other_xs = np.where((mask > 0) & ~flight_component)
    overlay = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    for x, y in zip(all_x, all_y, strict=True):
        cv2.circle(overlay, (int(x), int(round(y))), 1, (0, 0, 255), -1)
    overlay_path = root / f"figure_{spec['figure']}_flight_trace_overlay.png"
    if not cv2.imwrite(str(overlay_path), overlay):
        raise OSError(f"could not write trace overlay: {overlay_path}")

    component_box = [int(value) for value in stats[component_index, :4]]
    record = {
        "figure": spec["figure"],
        "source_crop": str(image_path.relative_to(root)),
        "source_crop_sha256": crop_hash,
        "overlay": overlay_path.name,
        "overlay_sha256": sha256(overlay_path),
        "solid_component_area_px": area,
        "solid_component_bbox_xywh": component_box,
        "trace_pixel_domain": [int(all_x[0]), int(all_x[-1])],
        "gray_threshold_below": GRAY_THRESHOLD,
        "method": "largest 8-connected dark trace inside the declared plot ROI; per-column median line center",
    }
    return all_x, all_y, np.column_stack((other_xs, other_ys)), record


def nearest_other_line_distance(px: float, py: float, other: np.ndarray) -> float | None:
    if other.size == 0:
        return None
    nearby = other[np.abs(other[:, 0] - px) <= 3]
    if nearby.size == 0:
        return None
    vertical_distance = np.abs(nearby[:, 1] - py)
    vertical_distance = vertical_distance[vertical_distance <= 35]
    if vertical_distance.size == 0:
        return None
    return float(np.min(vertical_distance))


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"no digitized rows for {path.name}")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument("--source-pdf", type=Path, help="optional local source PDF to verify against its recorded digest")
    args = parser.parse_args()
    root = args.output_dir.resolve()
    source_pdf_verified = False
    if args.source_pdf is not None:
        actual_pdf_hash = sha256(args.source_pdf)
        if actual_pdf_hash != SOURCE_PDF_SHA256:
            raise ValueError(f"source PDF digest mismatch: {args.source_pdf}")
        source_pdf_verified = True

    figure_results: list[dict[str, object]] = []
    outputs: dict[str, list[dict[str, object]]] = {}
    for spec in FIGURES:
        xs, ys, other, result = extract_solid_flight_curve(spec, root)
        x_axis = fit_axis(spec["x_tick_pixels"], spec["x_tick_values"])
        y_axis = fit_axis(spec["y_tick_pixels"], spec["y_tick_values"])
        x_to_pixel = (np.arange(spec["sample_start"], spec["sample_stop"] + 1, spec["sample_step"]) - x_axis["value_intercept"]) / x_axis["value_per_pixel"]
        samples = np.arange(spec["sample_start"], spec["sample_stop"] + 1, spec["sample_step"], dtype=float)
        y_pixels = np.interp(x_to_pixel, xs, ys)
        y_values = y_axis["value_per_pixel"] * y_pixels + y_axis["value_intercept"]
        x_uncertainty = PIXEL_CENTER_BOUND * abs(x_axis["value_per_pixel"])
        y_uncertainty = PIXEL_CENTER_BOUND * abs(y_axis["value_per_pixel"])

        rows: list[dict[str, object]] = []
        for index, (x_value, x_pixel, y_pixel, y_value) in enumerate(zip(samples, x_to_pixel, y_pixels, y_values, strict=True), start=1):
            other_distance = nearest_other_line_distance(float(x_pixel), float(y_pixel), other)
            rows.append(
                {
                    "point_id": f"fig{spec['figure']}-{index:03d}",
                    "figure": spec["figure"],
                    "curve": "Flight (solid)",
                    spec["x_name"]: f"{x_value:.3f}",
                    spec["y_name"]: f"{y_value:.3f}",
                    spec["x_si_name"]: f"{x_value * spec['x_to_si']:.6f}",
                    spec["y_si_name"]: f"{y_value * spec['y_to_si']:.6f}",
                    "pixel_x": f"{x_pixel:.3f}",
                    "pixel_y": f"{y_pixel:.3f}",
                    "digitization_bound_x": f"{x_uncertainty:.6f}",
                    "digitization_bound_y": f"{y_uncertainty:.6f}",
                    "near_nominal_curve_px": "" if other_distance is None else f"{other_distance:.3f}",
                    "line_overlap_ambiguous": str(other_distance is not None and other_distance <= OVERLAP_FLAG_PX).lower(),
                    "radar_measurement_uncertainty": "not reported for this plotted radar series",
                }
            )
        output_name = "altitude_range_candidate.csv" if spec["figure"] == 15 else "velocity_time_candidate.csv"
        outputs[output_name] = rows
        result.update(
            {
                "measurement": spec["reported_measurement"],
                "axis_calibration": {
                    "x_name": spec["x_name"],
                    "x_unit": spec["x_tick_unit"],
                    "x_tick_pixels": spec["x_tick_pixels"],
                    "x_tick_values": spec["x_tick_values"],
                    **{f"x_{key}": value for key, value in x_axis.items()},
                    "y_name": spec["y_name"],
                    "y_unit": spec["y_tick_unit"],
                    "y_tick_pixels": spec["y_tick_pixels"],
                    "y_tick_values": spec["y_tick_values"],
                    **{f"y_{key}": value for key, value in y_axis.items()},
                },
                "sample_domain": [spec["sample_start"], spec["sample_stop"], spec["sample_step"]],
                "sample_count": len(rows),
                "digitization_uncertainty": {
                    "centerline_pixel_bound": PIXEL_CENTER_BOUND,
                    "x_bound_in_plot_units": x_uncertainty,
                    "y_bound_in_plot_units": y_uncertainty,
                    "radar_measurement_uncertainty": "not reported; not inferred from the report's separate 3 percent telemetry statement",
                },
            }
        )
        figure_results.append(result)

    for filename, rows in outputs.items():
        write_csv(root / filename, rows)

    script_path = Path(__file__).resolve()
    metadata = {
        "schema_id": "nasa-wasp-mission-plot-digitization-candidate-v1",
        "status": "plot_digitized_candidate",
        "claim_status": "not_accepted",
        "source": {
            "title": "Description and Flight Performance Results of the WASP Sounding Rocket",
            "authors": ["J. F. De Pauw", "L. E. Steffens", "J. A. Yuska"],
            "publication": "NASA-TM-X-1518 (1968)",
            "record_url": SOURCE_RECORD_URL,
            "pdf_url": SOURCE_PDF_URL,
            "pdf_sha256": SOURCE_PDF_SHA256,
            "pdf_supplied_and_digest_verified_this_run": source_pdf_verified,
            "rights": "NASA NTRS record identifies the report as Work of the US Government; Public Use Permitted. The figures are attributed to the report; review source credits before redistribution.",
            "figures": [15, 17],
        },
        "measurement_scope": {
            "vehicle": "Two-stage WASP sounding rocket with two Recruit motors on the first stage",
            "launch_date": "1966-06-07",
            "launch_elevation_deg": 77.7,
            "launch_azimuth_deg": 85.0,
            "radar": ["FPQ-6", "FPS-16"],
            "reported_telemetry_accuracy": "The report states transmitted telemetry data are considered accurate within 3 percent. This is not applied as the uncertainty of the radar-derived curves digitized here.",
            "radar_curve_uncertainty": "Not reported in the inspected figures or accompanying text; digitization bounds are separate.",
        },
        "digitization": {
            "source_render_tool": "Poppler pdftoppm",
            "render_dpi": 300,
            "pdf_pages_one_based": [23, 24],
            "method": "largest 8-connected dark trace inside each declared plot ROI; per-column median line center; actual Flight curve identified by the solid line style",
            "gray_threshold_below": GRAY_THRESHOLD,
            "centerline_pixel_bound": PIXEL_CENTER_BOUND,
            "near_nominal_flag_threshold_px": OVERLAP_FLAG_PX,
            "figures": figure_results,
            "script_sha256": sha256(script_path),
            "outputs": {name: sha256(root / name) for name in outputs},
        },
        "limitations": [
            "The report provides plotted curves, not raw indexed radar samples.",
            "Digitized values are candidate observations and must not be represented as raw measurements.",
            "Figure 15 contains altitude versus range but no paired time coordinate; it is kept separate from Figure 17 velocity versus time.",
            "The report's 3 percent statement applies to telemetered data and does not establish uncertainty for these radar-derived curves.",
            "Flight and nominal curves overlap in parts of both figures; flagged rows retain a line-separation diagnostic.",
            "One two-stage, inclined flight cannot validate the current vertical single-stage propagator or establish general mission-model validity.",
            "No calibration/holdout split or provider comparison has been accepted.",
        ],
        "provider_comparison_created": False,
        "physical_validation_verified": False,
        "production_claim_allowed": False,
    }
    (root / "digitization_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(outputs['altitude_range_candidate.csv'])} altitude/range rows and {len(outputs['velocity_time_candidate.csv'])} velocity/time rows")
    print(f"metadata: {root / 'digitization_metadata.json'}")


if __name__ == "__main__":
    main()
