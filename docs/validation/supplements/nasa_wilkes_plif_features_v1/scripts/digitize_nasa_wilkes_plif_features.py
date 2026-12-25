#!/usr/bin/env python3
"""Digitize candidate PLIF feature markers in NASA Wilkes figures 9–11.

This extracts blue experimental marker centers from the checked-in chart
crops. The data are plot-derived screening candidates, not original PLIF
measurements or accepted provider validation.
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
SOURCE_PDF_SHA256 = "f82c9f7d6ebd165e5e5fbd2d2349784d84220614fd21aef13f1b31ae733d9955"
SOURCE_RECORD_URL = "https://ntrs.nasa.gov/citations/20060004779"
SOURCE_PDF_URL = "https://ntrs.nasa.gov/api/citations/20060004779/downloads/20060004779.pdf"
PIXEL_UNCERTAINTY = 2.5

FIGURES = (
    {
        "figure": 9,
        "feature": "primary_wavelength_over_exit_diameter",
        "quantity": "w/D_e",
        "image": "source_excerpts/figure_9_primary_wavelength.png",
        "overlay": "figure_9_primary_wavelength_overlay.png",
        "sha256": "8e9d3d0dc272339622f189a5134d6e2aab3b042a105351efce9529b51359d7c9",
        "width": 589,
        "height": 387,
        "axis": {"x_min_px": 68.0, "x_max_px": 574.0, "y_min_px": 325.0, "y_max_px": 14.0, "x_min": 0.0, "x_max": 40.0, "y_min": 0.0, "y_max": 7.0},
        "excluded_rectangles": [[76, 19, 215, 66], [410, 185, 585, 292]],
    },
    {
        "figure": 10,
        "feature": "mach_disk_diameter_over_exit_diameter",
        "quantity": "D_m/D_e",
        "image": "source_excerpts/figure_10_mach_disk_diameter.png",
        "overlay": "figure_10_mach_disk_diameter_overlay.png",
        "sha256": "8a46fa8d4ef547a2a36386f80bf69f48745254b67179bec9f447ab5d5e62b695",
        "width": 587,
        "height": 390,
        "axis": {"x_min_px": 80.0, "x_max_px": 572.0, "y_min_px": 329.0, "y_max_px": 21.0, "x_min": 0.0, "x_max": 40.0, "y_min": 0.0, "y_max": 3.5},
        "excluded_rectangles": [[76, 19, 215, 66], [395, 178, 582, 295]],
    },
    {
        "figure": 11,
        "feature": "mach_disk_location_over_exit_diameter",
        "quantity": "x_m/D_e",
        "image": "source_excerpts/figure_11_mach_disk_location.png",
        "overlay": "figure_11_mach_disk_location_overlay.png",
        "sha256": "7c745c1e63d0b0c19bbb58ae793bf2345c06d2c66abd0b8f6be0bab73c0926db",
        "width": 583,
        "height": 381,
        "axis": {"x_min_px": 63.0, "x_max_px": 569.0, "y_min_px": 321.0, "y_max_px": 10.0, "x_min": 0.0, "x_max": 40.0, "y_min": 0.0, "y_max": 7.0},
        "excluded_rectangles": [[65, 16, 215, 65], [400, 180, 580, 295]],
    },
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def detect(spec: dict[str, object], root: Path) -> tuple[list[dict[str, float]], Path]:
    image_path = root / str(spec["image"])
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"cannot read source crop: {image_path}")
    height, width = image.shape[:2]
    if (width, height) != (spec["width"], spec["height"]):
        raise ValueError(f"unexpected dimensions for {image_path.name}: {(width, height)}")
    if sha256(image_path) != spec["sha256"]:
        raise ValueError(f"source crop digest mismatch: {image_path.name}")

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array((85, 45, 35)), np.array((140, 255, 255)))
    allowed = np.zeros_like(mask)
    allowed[16 : height - 16, 70 : width - 5] = 255
    mask = cv2.bitwise_and(mask, allowed)
    for x0, y0, x1, y1 in spec["excluded_rectangles"]:
        mask[y0:y1, x0:x1] = 0

    circles = cv2.HoughCircles(
        mask,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=7,
        param1=80,
        param2=10,
        minRadius=3,
        maxRadius=7,
    )
    if circles is None:
        raise ValueError(f"no experimental markers detected in figure {spec['figure']}")

    axis = spec["axis"]
    candidates = []
    for center_x, center_y, radius in circles[0]:
        if not (axis["x_min_px"] + 2 < center_x < axis["x_max_px"] - 2):
            continue
        if not (axis["y_max_px"] + 2 < center_y < axis["y_min_px"] - 2):
            continue
        jpr = axis["x_min"] + (center_x - axis["x_min_px"]) * (
            (axis["x_max"] - axis["x_min"]) / (axis["x_max_px"] - axis["x_min_px"])
        )
        feature = axis["y_min"] + (axis["y_min_px"] - center_y) * (
            (axis["y_max"] - axis["y_min"]) / (axis["y_min_px"] - axis["y_max_px"])
        )
        candidates.append(
            {
                "x_px": float(center_x),
                "y_px": float(center_y),
                "radius_px": float(radius),
                "jpr": float(jpr),
                "feature": float(feature),
            }
        )

    candidates.sort(key=lambda row: (row["jpr"], row["feature"]))
    overlay = image.copy()
    for row in candidates:
        center = (round(row["x_px"]), round(row["y_px"]))
        cv2.circle(overlay, center, round(row["radius_px"]), (0, 210, 0), 1)
        cv2.drawMarker(overlay, center, (0, 0, 255), cv2.MARKER_CROSS, 5, 1)
    overlay_path = root / str(spec["overlay"])
    if not cv2.imwrite(str(overlay_path), overlay):
        raise OSError(f"failed to write review overlay: {overlay_path}")
    return candidates, overlay_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.output_dir.resolve()

    rows: list[dict[str, object]] = []
    figure_results = []
    for spec in FIGURES:
        points, overlay_path = detect(spec, root)
        axis = spec["axis"]
        x_unc = PIXEL_UNCERTAINTY * (axis["x_max"] - axis["x_min"]) / (
            axis["x_max_px"] - axis["x_min_px"]
        )
        y_unc = PIXEL_UNCERTAINTY * (axis["y_max"] - axis["y_min"]) / abs(
            axis["y_min_px"] - axis["y_max_px"]
        )
        for index, point in enumerate(points, start=1):
            rows.append(
                {
                    "figure": spec["figure"],
                    "feature": spec["feature"],
                    "quantity": spec["quantity"],
                    "point_id": f"fig{spec['figure']}-{index:03d}",
                    "jet_pressure_ratio": f"{point['jpr']:.6f}",
                    "feature_value": f"{point['feature']:.6f}",
                    "feature_unit": "exit_diameter_ratio",
                    "pixel_center_x": f"{point['x_px']:.3f}",
                    "pixel_center_y": f"{point['y_px']:.3f}",
                    "detected_marker_radius_px": f"{point['radius_px']:.3f}",
                    "digitization_uncertainty_jpr": f"{x_unc:.6f}",
                    "digitization_uncertainty_feature": f"{y_unc:.6f}",
                    "experimental_uncertainty": "not_reported_per_point",
                    "reynolds_number": "not_reported_per_point",
                    "case_identity": "not_reported_per_point",
                }
            )
        figure_results.append(
            {
                "figure": spec["figure"],
                "feature": spec["feature"],
                "source_crop": spec["image"],
                "source_crop_sha256": spec["sha256"],
                "overlay": spec["overlay"],
                "overlay_sha256": sha256(overlay_path),
                "axis_frame_pixels": spec["axis"],
                "candidate_marker_count": len(points),
                "digitization_uncertainty": {
                    "combined_pixel_bound": PIXEL_UNCERTAINTY,
                    "jet_pressure_ratio": x_unc,
                    "feature_ratio": y_unc,
                },
            }
        )

    csv_path = root / "wilkes_plif_feature_points_candidate.csv"
    columns = list(rows[0])
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    script_path = Path(__file__).resolve()
    metadata = {
        "schema_id": "nasa-wilkes-plif-feature-digitization-candidate-v1",
        "status": "plot_digitized_candidate",
        "claim_status": "not_accepted",
        "source": {
            "title": "Fluorescence Imaging of Underexpanded Jets and Comparison with CFD",
            "authors": ["J. A. Wilkes", "C. M. Glass", "P. M. Danehy", "R. J. Nowak"],
            "publication": "AIAA Paper 2006-0910",
            "record_url": SOURCE_RECORD_URL,
            "pdf_url": SOURCE_PDF_URL,
            "pdf_sha256": SOURCE_PDF_SHA256,
            "rights": "NASA NTRS record reports Public Use Permitted",
            "figures": [9, 10, 11],
        },
        "measurement_scope": {
            "facility": "seeded nitrogen sonic-orifice free jet",
            "seed": "0.5% nitric oxide in nitrogen, as described in the paper",
            "jet_pressure_ratio_definition": "nozzle exit static pressure divided by ambient pressure",
            "features": ["primary wavelength / exit diameter", "Mach-disk diameter / exit diameter", "Mach-disk location / exit diameter"],
            "measurement_type": "planar PLIF geometry features",
        },
        "digitization": {
            "method": "HSV blue-marker mask plus OpenCV Hough circle centers; displayed overlays visually checked against chart markers",
            "opencv_version": cv2.__version__,
            "hsv_lower_bgr_converted": [85, 45, 35],
            "hsv_upper": [140, 255, 255],
            "hough": {"dp": 1.2, "min_distance_px": 7, "param1": 80, "param2": 10, "radius_px": [3, 7]},
            "pixel_location_bound": PIXEL_UNCERTAINTY,
            "pixel_bound_interpretation": "conservative center-location and axis-frame digitization envelope, not a statistical confidence interval; excludes experimental uncertainty",
            "script": script_path.name,
            "script_sha256": sha256(script_path),
            "csv_sha256": sha256(csv_path),
            "figures": figure_results,
        },
        "limitations": [
            "The paper gives plotted observations, not original indexed marker data.",
            "The plotted markers are not identified by per-point Reynolds number or case identity.",
            "Multiple Reynolds numbers were tested; JPR alone does not identify a unique operating condition.",
            "No independent held-out split or compatible sonic-orifice provider comparison has been established.",
            "The CSV records detected plotted-marker centers and is not a raw-data archive.",
            "PLIF image brightness is not spectral radiance and does not validate Signature, ray transfer, or FPA.",
        ],
    }
    metadata_path = root / "digitization_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"candidate_points": len(rows), "figures": figure_results}, indent=2))


if __name__ == "__main__":
    main()
