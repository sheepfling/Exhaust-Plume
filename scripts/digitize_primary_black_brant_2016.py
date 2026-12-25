from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TypedDict, cast
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from PIL import Image, ImageDraw, __version__ as PILLOW_VERSION


SOURCE_PDF_SHA256 = "8228e34a7f8082307b3f4fe3a6fce3735aa2195a7d04bcc9b2769fcf3885a7f4"
SOURCE_ID = "black_brant_1997_ir"
BENCHMARK_ID = "RP-IR-001"
CASE_ID = "black_brant_7p9_km_figure8"
PDF_PAGE = 11
PRINTED_PAGE = 10
WAVENUMBER_RANGE_CM_INVERSE = (1900.0, 5000.0)
PLOT_WAVENUMBER_RANGE_CM_INVERSE = (1500.0, 5250.0)
PAGE_SIZE_PT = (595.0, 842.0)
RENDER_DPI = 300
RED = "rgb(100%, 0%, 0%)"
BLACK = "rgb(0%, 0%, 0%)"
TOKEN_RE = re.compile(r"[A-Za-z]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
MATRIX_RE = re.compile(r"matrix\(([^)]+)\)")

AUTHORS = "V. Rialland, A. Guy, D. Gueyffier, P. Perez, A. Roblin, and T. Smithson"
TITLE = "Infrared signature modelling of a rocket jet plume – comparison with flight measurements"
JOURNAL = "Journal of Physics: Conference Series 676 (2016) 012020"
DOI = "https://doi.org/10.1088/1742-6596/676/1/012020"
LICENSE = "Creative Commons Attribution 3.0 (CC BY 3.0)"

CSV_FIELDS = (
    "benchmark_id",
    "case_id",
    "source_id",
    "source_figure",
    "source_curve_vertex_index",
    "wavenumber_cm_inverse",
    "wavelength_um_derived",
    "relative_apparent_spectral_intensity_peak_normalized",
    "wavenumber_digitization_uncertainty_cm_inverse_abs_upper_bound",
    "relative_intensity_digitization_uncertainty_abs_upper_bound",
    "page_x_pt",
    "page_y_pt",
    "extraction_method",
)
Matrix = tuple[float, float, float, float, float, float]
Point = tuple[float, float]


class SvgPath(TypedDict):
    attributes: dict[str, str]
    points: list[Point]
    matrix: Matrix
####


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Extract the measured red vector curve from Black Brant article "
            "Figure 8 as a normalized, non-absolute spectrum."
        )
    )
    parser.add_argument("--pdf", type=Path, required=True, help="Primary IOP article PDF.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Isolated supplement directory.")
    parser.add_argument("--zip-output", type=Path, help="Supplement ZIP path; defaults to OUTPUT_DIR.zip.")
    return parser.parse_args()
####


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
        ####
    ####
    return digest.hexdigest()
####


def parse_transform(value: str | None) -> Matrix:
    if value is None:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ####
    match = MATRIX_RE.fullmatch(value.strip())
    if match is None:
        raise ValueError(f"Unsupported SVG transform: {value!r}")
    ####
    numbers = tuple(float(part.strip()) for part in match.group(1).split(","))
    if len(numbers) != 6:
        raise ValueError(f"Expected six SVG matrix values, got {numbers!r}")
    ####
    return cast(Matrix, numbers)
####


def parse_path_points(data: str) -> list[tuple[float, float]]:
    tokens = TOKEN_RE.findall(data)
    points: list[tuple[float, float]] = []
    index = 0
    command: str | None = None
    while index < len(tokens):
        token = tokens[index]
        if token.isalpha():
            command = token
            index += 1
            if command in {"Z", "z"}:
                command = None
                continue
            ####
            if command not in {"M", "L"}:
                raise ValueError(f"Unsupported SVG path command: {command}")
            ####
            continue
        ####
        if command is None or index + 1 >= len(tokens):
            raise ValueError("Malformed SVG path data")
        ####
        x = float(tokens[index])
        y = float(tokens[index + 1])
        points.append((x, y))
        index += 2
        if command == "M":
            command = "L"
        ####
    ####
    return points
####


def page_points(points: list[Point], matrix: Matrix) -> list[Point]:
    a, b, c, d, e, f = matrix
    return [(a * x + c * y + e, b * x + d * y + f) for x, y in points]
####


def paths_from_svg(svg_path: Path) -> list[SvgPath]:
    root = ET.parse(svg_path).getroot()
    result: list[SvgPath] = []
    for element in root.iter():
        if not element.tag.endswith("path"):
            continue
        ####
        if element.attrib.get("stroke") not in {BLACK, RED} or element.attrib.get("fill") != "none":
            continue
        ####
        data = element.attrib.get("d", "")
        points = parse_path_points(data)
        if not points:
            continue
        ####
        result.append(
            {
                "attributes": element.attrib,
                "points": points,
                "matrix": parse_transform(element.attrib.get("transform")),
            }
        )
    ####
    return result
####


def get_axes(paths: list[SvgPath]) -> dict[str, float]:
    horizontal: list[tuple[float, float, float]] = []
    vertical: list[tuple[float, float, float]] = []
    for path in paths:
        attributes = path["attributes"]
        points = path["points"]
        if attributes.get("stroke") != BLACK or len(points) != 2:
            continue
        ####
        transformed = page_points(points, path["matrix"])
        (x0, y0), (x1, y1) = transformed
        if abs(y1 - y0) < 0.05 and abs(x1 - x0) > 100.0:
            horizontal.append((abs(x1 - x0), min(x0, x1), (y0 + y1) / 2.0))
        ####
        if abs(x1 - x0) < 0.05 and abs(y1 - y0) > 100.0:
            vertical.append((abs(y1 - y0), (x0 + x1) / 2.0, min(y0, y1)))
        ####
    ####
    if not horizontal or not vertical:
        raise ValueError("Could not identify the Figure 8 x/y axes in source SVG")
    ####

    y_length, y_axis_x, y_top = max(vertical)
    y_bottom = y_top + y_length
    axis_candidates = [
        candidate
        for candidate in horizontal
        if abs(candidate[1] - y_axis_x) <= 0.5 and abs(candidate[2] - y_bottom) <= 0.5
    ]
    if not axis_candidates:
        raise ValueError("Detected Figure 8 axes do not share their expected origin")
    ####
    x_length, x_min, x_bottom = max(axis_candidates)
    return {
        "x_min_pt": x_min,
        "x_max_pt": x_min + x_length,
        "y_top_pt": y_top,
        "y_bottom_pt": x_bottom,
        "x_axis_length_pt": x_length,
        "y_axis_length_pt": y_length,
    }
####


def find_measured_curve(paths: list[SvgPath]) -> SvgPath:
    candidates = []
    for path in paths:
        attributes = path["attributes"]
        if attributes.get("stroke") == RED and attributes.get("fill") == "none":
            candidates.append(path)
        ####
    ####
    if not candidates:
        raise ValueError("Could not find the red measured spectrum in Figure 8")
    ####
    measured = max(candidates, key=lambda item: len(item["points"]))
    if len(measured["points"]) < 1000:
        raise ValueError("The selected red path is too short to be the measured spectrum")
    ####
    return measured
####


def render_page(pdf_path: Path, scratch: Path) -> tuple[Path, str]:
    executable = shutil.which("pdftocairo")
    if executable is None:
        raise SystemExit("pdftocairo is required to reproduce the vector extraction")
    ####
    version_result = subprocess.run(
        [executable, "-v"], check=False, capture_output=True, text=True
    )
    version = (version_result.stderr or version_result.stdout).strip().splitlines()[0]
    svg_path = scratch / "page.svg"
    svg_prefix = scratch / "page"
    subprocess.run(
        [executable, "-f", str(PDF_PAGE), "-l", str(PDF_PAGE), "-svg", str(pdf_path), str(svg_prefix)],
        check=True,
        capture_output=True,
        text=True,
    )
    generated_svg = scratch / "page"
    if not generated_svg.is_file():
        raise FileNotFoundError("pdftocairo did not produce its expected single-page SVG")
    ####
    generated_svg.rename(svg_path)

    png_prefix = scratch / "page_render"
    subprocess.run(
        [
            executable,
            "-f",
            str(PDF_PAGE),
            "-l",
            str(PDF_PAGE),
            "-singlefile",
            "-png",
            "-r",
            str(RENDER_DPI),
            str(pdf_path),
            str(png_prefix),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    png_path = scratch / "page_render.png"
    if not png_path.is_file():
        raise FileNotFoundError("pdftocairo did not produce its expected page raster")
    ####
    return svg_path, version
####


def write_deterministic_zip(files: list[Path], base: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w", compression=ZIP_STORED) as archive:
        for file_path in sorted(files, key=lambda item: item.relative_to(base).as_posix()):
            relative = file_path.relative_to(base).as_posix()
            info = ZipInfo(relative, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, file_path.read_bytes())
        ####
    ####
####


def main() -> None:
    args = parse_args()
    pdf_path = args.pdf
    base = args.output_dir
    zip_path = args.zip_output or Path(f"{base}.zip")
    if sha256(pdf_path) != SOURCE_PDF_SHA256:
        raise SystemExit("Black Brant article PDF hash mismatch")
    ####

    data_dir = base / "data"
    excerpts_dir = base / "source_excerpts"
    scripts_dir = base / "scripts"
    for directory in (data_dir, excerpts_dir, scripts_dir):
        directory.mkdir(parents=True, exist_ok=True)
    ####

    with tempfile.TemporaryDirectory(prefix="black-brant-figure8-") as temporary:
        scratch = Path(temporary)
        svg_path, pdftocairo_version = render_page(pdf_path, scratch)
        source_svg_sha256 = sha256(svg_path)
        paths = paths_from_svg(svg_path)
        axes = get_axes(paths)
        curve = find_measured_curve(paths)
        curve_attrs = curve["attributes"]
        raw_points = curve["points"]
        curve_matrix = curve["matrix"]
        transformed_points = page_points(raw_points, curve_matrix)

        x_axis_min, x_axis_max = PLOT_WAVENUMBER_RANGE_CM_INVERSE
        article_min, article_max = WAVENUMBER_RANGE_CM_INVERSE
        x_pt_per_cm_inverse = axes["x_axis_length_pt"] / (x_axis_max - x_axis_min)
        data_points: list[tuple[int, float, float, float, float]] = []
        for source_index, (page_x, page_y) in enumerate(transformed_points):
            wavenumber = x_axis_min + (page_x - axes["x_min_pt"]) / x_pt_per_cm_inverse
            if article_min <= wavenumber <= article_max:
                if not axes["y_top_pt"] - 0.75 <= page_y <= axes["y_bottom_pt"] + 0.75:
                    raise ValueError(f"Measured curve vertex {source_index} falls outside plot y bounds")
                ####
                signal = axes["y_bottom_pt"] - page_y
                data_points.append((source_index, wavenumber, page_x, page_y, signal))
            ####
        ####
        if len(data_points) < 1000:
            raise ValueError(f"Expected at least 1000 measured curve vertices, got {len(data_points)}")
        ####

        wavenumbers = [item[1] for item in data_points]
        if any(right + 1e-8 < left for left, right in zip(wavenumbers, wavenumbers[1:])):
            raise ValueError("Measured spectrum x coordinates are not monotonic")
        ####
        peak_signal_pt = max(item[4] for item in data_points)
        if peak_signal_pt <= 0.0:
            raise ValueError("Measured curve has no positive signal above its x-axis baseline")
        ####

        matrix = curve_matrix
        x_scale_pt_per_path_unit = abs(matrix[0])
        y_scale_pt_per_path_unit = abs(matrix[3])
        if x_scale_pt_per_path_unit <= 0.0 or y_scale_pt_per_path_unit <= 0.0:
            raise ValueError("Measured path has a degenerate SVG transform")
        ####
        stroke_width_user = float(curve_attrs["stroke-width"])
        half_stroke_x_pt = stroke_width_user * x_scale_pt_per_path_unit / 2.0
        half_stroke_y_pt = stroke_width_user * y_scale_pt_per_path_unit / 2.0
        x_uncertainty = half_stroke_x_pt / x_pt_per_cm_inverse
        if peak_signal_pt <= half_stroke_y_pt:
            raise ValueError("Curve stroke width is too large for normalized uncertainty estimate")
        ####
        relative_uncertainty_upper = (2.0 * half_stroke_y_pt) / (peak_signal_pt - half_stroke_y_pt)

        csv_path = data_dir / "black_brant_figure8_measured_shape.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=CSV_FIELDS, lineterminator="\n")
            writer.writeheader()
            for row_index, (source_index, wavenumber, page_x, page_y, signal) in enumerate(data_points):
                relative = max(0.0, signal / peak_signal_pt)
                writer.writerow(
                    {
                        "benchmark_id": BENCHMARK_ID,
                        "case_id": CASE_ID,
                        "source_id": SOURCE_ID,
                        "source_figure": "Figure 8, PDF page 11 / printed page 10",
                        "source_curve_vertex_index": source_index,
                        "wavenumber_cm_inverse": f"{wavenumber:.6f}",
                        "wavelength_um_derived": f"{10000.0 / wavenumber:.9f}",
                        "relative_apparent_spectral_intensity_peak_normalized": f"{relative:.9f}",
                        "wavenumber_digitization_uncertainty_cm_inverse_abs_upper_bound": f"{x_uncertainty:.6f}",
                        "relative_intensity_digitization_uncertainty_abs_upper_bound": f"{relative_uncertainty_upper:.9f}",
                        "page_x_pt": f"{page_x:.6f}",
                        "page_y_pt": f"{page_y:.6f}",
                        "extraction_method": "primary_article_svg_red_measured_curve_vector_trace",
                    }
                )
            ####
        ####

        render_path = scratch / "page_render.png"
        page_image = Image.open(render_path).convert("RGB")
        scale_x = page_image.width / PAGE_SIZE_PT[0]
        scale_y = page_image.height / PAGE_SIZE_PT[1]
        crop_box_pt = (
            axes["x_min_pt"] - 50.0,
            axes["y_top_pt"] - 12.0,
            axes["x_max_pt"] + 20.0,
            axes["y_bottom_pt"] + 36.0,
        )
        crop_box_px = (
            round(crop_box_pt[0] * scale_x),
            round(crop_box_pt[1] * scale_y),
            round(crop_box_pt[2] * scale_x),
            round(crop_box_pt[3] * scale_y),
        )
        source_crop = page_image.crop(crop_box_px)
        crop_path = excerpts_dir / "black_brant_figure8_source_crop.png"
        source_crop.save(crop_path, format="PNG", optimize=False)

        overlay = source_crop.copy()
        draw = ImageDraw.Draw(overlay)
        overlay_points: list[tuple[int, int]] = []
        for _, _, page_x, page_y, _ in data_points:
            overlay_points.append(
                (
                    round(page_x * scale_x) - crop_box_px[0],
                    round(page_y * scale_y) - crop_box_px[1],
                )
            )
        ####
        draw.line(overlay_points, fill=(0, 190, 255), width=1, joint="curve")
        overlay_path = excerpts_dir / "black_brant_figure8_digitization_overlay.png"
        overlay.save(overlay_path, format="PNG", optimize=False)

        script_path = Path(__file__).resolve()
        packaged_script = scripts_dir / script_path.name
        shutil.copyfile(script_path, packaged_script)
    ####

    unique_x = sorted(set(round(value, 8) for value in wavenumbers))
    unique_spacings = [right - left for left, right in zip(unique_x, unique_x[1:])]
    point_count = len(data_points)
    metadata = {
        "digitization_id": "black_brant_figure8_measured_shape_primary_v1",
        "benchmark_id": BENCHMARK_ID,
        "case_id": CASE_ID,
        "source_id": SOURCE_ID,
        "status": "primary_figure8_vector_curve_digitized_shape_only",
        "primary_source": {
            "authors": AUTHORS,
            "title": TITLE,
            "journal_citation": JOURNAL,
            "doi": DOI,
            "license": LICENSE,
            "pdf_page_one_based": PDF_PAGE,
            "printed_page": PRINTED_PAGE,
            "figure": "Figure 8, measured DRDC curve (red legend entry)",
            "source_pdf_sha256": SOURCE_PDF_SHA256,
            "source_svg_sha256": source_svg_sha256,
            "rights_notice": "Article content is licensed under CC BY 3.0; preserve author, title, journal, and DOI attribution.",
        },
        "case_scope": {
            "altitude_m": 7900.0,
            "observer_slant_distance_m": 14221.0,
            "aspect_angle_deg": 112.4,
            "source_case_definition_member": "data/black_brant_7p9km_case.json in plume_validation_data_v8.zip",
            "measurement_view": "apparent spectral intensity as seen by the sensor",
        },
        "spectral_axis": {
            "source_axis": "wavenumber_cm_inverse",
            "source_axis_range_cm_inverse": [article_min, article_max],
            "plot_axis_range_cm_inverse": [x_axis_min, x_axis_max],
            "equivalent_wavelength_range_um": [10000.0 / article_max, 10000.0 / article_min],
            "wavelength_column": "Derived as wavelength_um = 10000 / wavenumber_cm_inverse; source values remain in wavenumber.",
            "measurement_spectral_resolution_cm_inverse": 4.0,
            "modeled_curve_resolution_cm_inverse": 5.0,
            "median_distinct_vector_vertex_spacing_cm_inverse": float(f"{sorted(unique_spacings)[len(unique_spacings) // 2]:.6f}"),
            "vector_vertex_count_in_range": point_count,
            "duplicate_wavenumber_vertices_retained": point_count - len(unique_x),
        },
        "ordinate": {
            "source_quantity": "apparent spectral intensity as seen by the sensor",
            "source_axis_unit_label": "W·sr⁻¹·cm (as printed)",
            "source_numeric_tick_values": None,
            "output_quantity": "relative apparent spectral intensity, peak normalized",
            "output_unit": "1",
            "normalization": "(x-axis baseline to measured-curve ordinate) / maximum measured-curve ordinate over 1900-5000 cm^-1",
            "absolute_radiometric_magnitude_recoverable": False,
        },
        "axis_calibration": {
            "method": "Extracted black x/y axis vector paths from the primary PDF page SVG; mapped the visible 1500-5250 cm^-1 plot axis linearly, then retained the article's 1900-5000 cm^-1 measurement interval.",
            "plot_bounds_page_pt": axes,
            "source_crop_bounds_page_pt": [float(f"{value:.6f}") for value in crop_box_pt],
            "svg_plot_to_page_transform": list(curve_matrix),
        },
        "digitization": {
            "method": "Trace centerline vertices of the red DRDC measured-curve vector path in the page SVG. Preserve source path order and duplicate abscissae; no smoothing or interpolation is applied.",
            "curve_stroke_width_svg_user_units": stroke_width_user,
            "wavenumber_uncertainty_cm_inverse_abs_upper_bound": float(f"{x_uncertainty:.6f}"),
            "relative_intensity_uncertainty_abs_upper_bound": float(f"{relative_uncertainty_upper:.9f}"),
            "uncertainty_scope": "Conservative figure-trace bound derived from half the vector stroke width and the plotted axis calibration. It excludes instrument, atmospheric, model, and original measurement uncertainty.",
            "point_count": point_count,
            "page_raster_dpi": RENDER_DPI,
            "source_crop_sha256": sha256(crop_path),
            "overlay_preview_sha256": sha256(overlay_path),
            "digitization_script_sha256": sha256(script_path),
            "pdftocairo_version": pdftocairo_version,
            "python_version": sys.version.split()[0],
            "pillow_version": PILLOW_VERSION,
        },
        "limitations": [
            "This supplement digitizes the published measured curve; it is not the raw DRDC measurement spectrum or the original 8x8 spectral-image frames.",
            "The source ordinate has no numeric tick labels. Values are normalized to the measured curve peak and are not absolute spectral radiance or radiant intensity.",
            "The source describes 4 cm^-1 instrument resolution; vector curve vertices are graphic path vertices, not independent 4 cm^-1 raw samples.",
            "The measured quantity is apparent and path affected. Provider comparison requires matching atmospheric path, line of sight, spectral response/resolution, and instrument processing.",
            "The source article reports a stable-thrust 7.9 km comparison case; this single figure does not validate temporal evolution, resolved ray radiance, or FPA pixels.",
        ],
        "required_attribution": f"Adapted from {AUTHORS}, ‘{TITLE},’ {JOURNAL}, {DOI}, licensed under CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/). Figure 8 curve digitized and peak normalized; no absolute ordinate values were available.",
    }
    metadata_path = data_dir / "black_brant_figure8_digitization_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    readme = f"""# Black Brant Figure 8 measured-spectrum shape supplement v1

This isolated supplement contains a digitization of the **measured red DRDC curve** in Figure 8, its source crop, a trace overlay, provenance and uncertainty metadata, and the replay script. It does not modify or bundle the Version 8 corpus or the original 51 spectral-image frames.

## Source and attribution

{AUTHORS}, “{TITLE},” *{JOURNAL}*. [Article DOI]({DOI}). The article is licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Required attribution: “Adapted from {AUTHORS}, ‘{TITLE},’ {JOURNAL}, {DOI}, licensed under CC BY 3.0. Figure 8 curve digitized and peak normalized; no absolute ordinate values were available.”

The source is Figure 8, PDF page {PDF_PAGE} (printed page {PRINTED_PAGE}), for the stated 7.9 km case. The plotted measurement is apparent spectral intensity as seen by the sensor, over 1900–5000 cm⁻¹. The paper gives 4 cm⁻¹ measurement resolution and 5 cm⁻¹ calculation resolution. The recovered case-definition member records an observer slant distance of 14,221 m and aspect angle of 112.4°.

## Data meaning

`data/black_brant_figure8_measured_shape.csv` contains {point_count} vector-curve vertices. `wavenumber_cm_inverse` preserves the source axis; `wavelength_um_derived` is calculated as 10,000 divided by wavenumber. The ordinate is normalized to a peak value of 1. The plot does not provide numeric ordinate ticks, so this file contains **no absolute radiometric quantity**. Duplicate wavenumbers are retained where the source polyline contains vertical segments. The vertices represent a traced figure curve, not independent raw 4 cm⁻¹ measurement bins.

Uncertainty columns give conservative figure-trace bounds derived from half the vector line width and the plot calibration. They do not include instrument, atmospheric, or experiment uncertainty. The full extraction details and limitations are in `data/black_brant_figure8_digitization_metadata.json`.

## Reproduction

Requires Python 3, Pillow, and Poppler `pdftocairo`. Run:

```sh
python3 scripts/digitize_primary_black_brant_2016.py \\
  --pdf /path/to/black_brant_2016_012020.pdf \\
  --output-dir /path/to/black_brant_1997_ir_primary_v1
```

The script verifies the primary PDF SHA-256, extracts the vector page with `pdftocairo`, identifies the plot axes and red measured-curve path, peak-normalizes the curve, and writes a deterministic ZIP bundle. `checksums.sha256` records hashes for every other packaged content file; the checksum manifest and ZIP are excluded.

## Validation scope

This is shape-level evidence only. Any provider comparison must first map the source to the same atmospheric path, line of sight, spectral response/resolution, and instrument processing. This figure cannot establish absolute spectral intensity, temporal response, resolved per-ray radiance, or FPA pixel response.
"""
    readme_path = base / "README.md"
    readme_path.write_text(readme, encoding="utf-8")

    packaged_files = [
        readme_path,
        csv_path,
        metadata_path,
        crop_path,
        overlay_path,
        packaged_script,
    ]
    checksum_path = base / "checksums.sha256"
    checksum_lines = [
        f"{sha256(path)}  {path.relative_to(base).as_posix()}"
        for path in sorted(packaged_files, key=lambda item: item.relative_to(base).as_posix())
    ]
    checksum_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    packaged_files.append(checksum_path)
    write_deterministic_zip(packaged_files, base, zip_path)
    print(
        json.dumps(
            {
                "output_dir": str(base),
                "zip_output": str(zip_path),
                "point_count": point_count,
                "wavenumber_range_cm_inverse": [min(wavenumbers), max(wavenumbers)],
                "normalized_peak": 1.0,
                "zip_sha256": sha256(zip_path),
            },
            indent=2,
        )
    )
####


if __name__ == "__main__":
    main()
####
