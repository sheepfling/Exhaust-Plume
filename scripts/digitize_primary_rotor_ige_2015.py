from __future__ import annotations

import csv
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import numpy as np
from PIL import Image

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Digitize NASA/TM-2016-219008 Figure 10 for RW-IGE-001.'
    )
    parser.add_argument('--pdf', type=Path, required=True, help='Official NASA report PDF.')
    parser.add_argument('--figure-image', type=Path, required=True, help='Figure 10 raster extracted from printed page 19.')
    parser.add_argument('--output-dir', type=Path, required=True, help='Directory for the member, metadata, figure, and README.')
    parser.add_argument('--zip-output', type=Path, help='Output path for the isolated member archive; defaults to OUTPUT_DIR.zip.')
    return parser.parse_args()
####


ARGS = parse_args()
BASE = ARGS.output_dir
DATA = BASE / 'data'
EXCERPTS = BASE / 'source_excerpts'
SCRIPT_OUTPUT = BASE / 'scripts' / Path(__file__).name
PDF_PATH = ARGS.pdf
FIGURE_PATH = ARGS.figure_image
ZIP_PATH = ARGS.zip_output or Path(f'{BASE}.zip')
PDF_SHA256 = '00b2e9dcb1fcf09f8961205a0b708085fb6d423077ce7fcabd81eba881f09d21'
FIGURE_SHA256 = '34ce1019683c4771a1b7d1f057789f93be348c327038f4529ccdcc8073ab3889'
REPORT = 'NASA/TM-2016-219008'
NTRS = 'https://ntrs.nasa.gov/citations/20160006428'
FIGURE_SOURCE = 'Tanner et al. (2015), Figure 10, printed page 19; NASA/TM-2016-219008'
RADII = (1.0, 1.25, 1.5, 1.6, 1.7, 1.8, 2.0, 2.5)
HEIGHTS = (0.87, 1.14, 1.50, 1.79, 2.09)
PROBES = (0.0075, 0.017, 0.047, 0.077, 0.107, 0.137, 0.197, 0.258, 0.348)
PANELS = {
    1.0: (72.5, 461.5, 32.0, 348.5),
    1.25: (552.5, 940.5, 32.0, 348.5),
    1.5: (1032.5, 1421.5, 32.0, 348.5),
    1.6: (72.5, 461.5, 442.0, 758.5),
    1.7: (552.5, 940.5, 442.0, 758.5),
    1.8: (1032.5, 1421.5, 442.0, 758.5),
    2.0: (72.5, 461.5, 851.5, 1168.5),
    2.5: (552.5, 940.5, 851.5, 1168.5),
}
SERIES = {
    0.87: (0, 85, 170),
    1.14: (255, 127, 0),
    1.50: None,
    1.79: (170, 170, 0),
    2.09: (0, 255, 255),
}
FIELDNAMES = (
    'benchmark_id', 'case_id', 'source_id', 'source_figure',
    'thrust_coefficient', 'observation_azimuth_deg',
    'radial_station_r_over_R', 'rotor_height_z_over_R',
    'probe_height_h_over_R', 'mean_radial_outwash_velocity_over_Vh',
    'digitization_uncertainty_abs', 'pixel_x', 'pixel_y',
    'extraction_method', 'quality_flag', 'measurement_kind', 'notes',
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
        ####
    ####
    return h.hexdigest()
####


def colored_mask(rgb: np.ndarray, target: tuple[int, int, int]) -> np.ndarray:
    work = rgb.astype(np.float64)
    chroma = work - work.mean(axis=2, keepdims=True)
    magnitude = np.linalg.norm(chroma, axis=2)
    color = np.asarray(target, dtype=np.float64)
    color -= color.mean()
    cosine = np.zeros(magnitude.shape, dtype=np.float64)
    valid = magnitude > 2.0
    cosine[valid] = (chroma[valid] @ color) / (
        magnitude[valid] * np.linalg.norm(color)
    )
    return (cosine > 0.985) & (magnitude > 3.0)
####


def rectsum(ii: np.ndarray, x0: np.ndarray, y0: np.ndarray,
            x1: np.ndarray, y1: np.ndarray) -> np.ndarray:
    return ii[y1 + 1, x1 + 1] - ii[y0, x1 + 1] - ii[y1 + 1, x0] + ii[y0, x0]
####


def ring_search(mask: np.ndarray, ycenter: float, xmin: int, xmax: int,
                ysearch: int = 2, radius: int = 7, thickness: int = 2
                ) -> tuple[int, int, int]:
    integral = np.pad(mask.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    xs = np.arange(xmin + radius, xmax - radius + 1)
    ys = np.arange(round(ycenter) - ysearch, round(ycenter) + ysearch + 1)
    X, Y = np.meshgrid(xs, ys)
    top = rectsum(integral, X-radius, Y-radius, X+radius, Y-radius+thickness-1)
    bottom = rectsum(integral, X-radius, Y+radius-thickness+1, X+radius, Y+radius)
    left = rectsum(integral, X-radius, Y-radius+thickness, X-radius+thickness-1, Y+radius-thickness)
    right = rectsum(integral, X+radius-thickness+1, Y-radius+thickness, X+radius, Y+radius-thickness)
    score = top + bottom + left + right
    iy, ix = np.unravel_index(int(np.argmax(score)), score.shape)
    return int(xs[ix]), int(ys[iy]), int(score[iy, ix])
####


def pchip_value(x: float, points: list[tuple[float, float]]) -> float:
    # Shape-preserving cubic interpolation, implemented for the one omitted marker.
    points = sorted(points)
    xs = np.asarray([p[0] for p in points], dtype=float)
    ys = np.asarray([p[1] for p in points], dtype=float)
    if len(xs) < 3:
        return float(np.interp(x, xs, ys))
    ####
    h = np.diff(xs)
    delta = np.diff(ys) / h
    slopes = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        if delta[i-1] == 0 or delta[i] == 0 or np.sign(delta[i-1]) != np.sign(delta[i]):
            slopes[i] = 0.0
        else:
            w1 = 2*h[i] + h[i-1]
            w2 = h[i] + 2*h[i-1]
            slopes[i] = (w1+w2)/(w1/delta[i-1] + w2/delta[i])
        ####
    ####
    slopes[0] = delta[0]
    slopes[-1] = delta[-1]
    j = max(0, min(len(xs)-2, int(np.searchsorted(xs, x)-1)))
    t = (x-xs[j])/h[j]
    return float((2*t**3-3*t**2+1)*ys[j] + (t**3-2*t**2+t)*h[j]*slopes[j]
                 + (-2*t**3+3*t**2)*ys[j+1] + (t**3-t**2)*h[j]*slopes[j+1])
####


if sha256(PDF_PATH) != PDF_SHA256:
    raise SystemExit('NASA PDF hash mismatch')
####
if sha256(FIGURE_PATH) != FIGURE_SHA256:
    raise SystemExit('Figure image hash mismatch')
####
image = np.asarray(Image.open(FIGURE_PATH).convert('RGB'), dtype=np.uint8)
if image.shape != (1221, 1430, 3):
    raise SystemExit(f'Unexpected primary figure shape {image.shape}')
####

masks: dict[float, np.ndarray] = {}
for z, color in SERIES.items():
    if color is None:
        a = image.astype(np.int16)
        maxv, minv = a.max(axis=2), a.min(axis=2)
        mask = (a.mean(axis=2) < 45) & ((maxv-minv) < 15)
        for y in (348, 349, 758, 759, 1168, 1169):
            mask[max(0, y-1):y+2, :] = False
        ####
        masks[z] = mask
    else:
        masks[z] = colored_mask(image, color)
    ####
####

observations: dict[tuple[float, float, float], dict[str, str]] = {}
black_values: dict[float, list[tuple[float, float]]] = {r: [] for r in RADII}
reconstruction_keys = {(1.8, 1.50, 0.137)}
for r in RADII:
    left, right, top, bottom = PANELS[r]
    for z in HEIGHTS:
        mask = masks[z]
        for h in PROBES:
            if r == 1.0 and h == 0.348:
                continue
            ####
            y = bottom - (h/0.4)*(bottom-top)
            if z == 1.50:
                px, py, evidence = ring_search(
                    mask, y, round(left+4), round(right-4), ysearch=2,
                )
                value = 2.0*(px-left)/(right-left)
                quality = 'digitized_marker'
                uncertainty = 0.04
                method = 'primary_pdf_black_marker_ring_detection'
                notes = f'Primary Figure 10 black-square ring score={evidence}.'
                if evidence < 20:
                    quality = 'digitized_marker_overlap'
                    uncertainty = 0.06
                    notes += ' Marker outline is partly obscured by overplotted series.'
                ####
                if (r, z, h) in reconstruction_keys:
                    continue
                ####
                black_values[r].append((h, value))
            else:
                cy = round(y)
                y0, y1 = max(0, cy-3), min(image.shape[0], cy+4)
                x0, x1 = max(0, round(left-2)), min(image.shape[1], round(right-7))
                yy, xx = np.nonzero(mask[y0:y1, x0:x1])
                if len(xx) == 0:
                    # Figure is clipped at Vr/Vh = 0; retain the plotted lower bound.
                    px, py, evidence = left, y, 0
                    value = 0.0
                    quality = 'digitized_marker_edge_clipped'
                    uncertainty = 0.06
                    method = 'primary_pdf_left_axis_censor'
                    notes = 'Marker is hidden at or beyond the Vr/Vh=0 plot boundary; value is the plotted lower bound.'
                else:
                    px = float(np.median(xx+x0))
                    py = float(cy)
                    evidence = len(xx)
                    value = 2.0*(px-left)/(right-left)
                    if value <= 0.08 or value >= 1.94:
                        quality = 'digitized_marker_edge_clipped'
                        uncertainty = 0.06
                        notes = f'Primary Figure 10 colored marker clipped at axis; colored-mask pixels={evidence}.'
                    elif evidence < 10:
                        quality = 'digitized_marker_overlap'
                        uncertainty = 0.06
                        notes = f'Primary Figure 10 colored marker overlaps another series; colored-mask pixels={evidence}.'
                    else:
                        quality = 'digitized_marker'
                        uncertainty = 0.04
                        notes = f'Primary Figure 10 colored-mask row median; pixels={evidence}.'
                    ####
                    method = 'primary_pdf_chroma_mask_row_median'
                ####
            ####
            observations[(r, z, h)] = {
                'benchmark_id': 'RW-IGE-001',
                'case_id': 'rw_ige_001_ct0p008_psi180',
                'source_id': 'nasa_army_rotor_ige_2015',
                'source_figure': FIGURE_SOURCE,
                'thrust_coefficient': '0.008000',
                'observation_azimuth_deg': '180.000',
                'radial_station_r_over_R': f'{r:.6f}',
                'rotor_height_z_over_R': f'{z:.6f}',
                'probe_height_h_over_R': f'{h:.6f}',
                'mean_radial_outwash_velocity_over_Vh': f'{value:.6f}',
                'digitization_uncertainty_abs': f'{uncertainty:.6f}',
                'pixel_x': f'{px:.3f}',
                'pixel_y': f'{py:.3f}',
                'extraction_method': method,
                'quality_flag': quality,
                'measurement_kind': 'measured_marker_digitized',
                'notes': notes,
            }
        ####
    ####
####

for r, z, h in reconstruction_keys:
    left, right, top, bottom = PANELS[r]
    value = pchip_value(h, black_values[r])
    y = bottom - (h/0.4)*(bottom-top)
    observations[(r, z, h)] = {
        'benchmark_id': 'RW-IGE-001',
        'case_id': 'rw_ige_001_ct0p008_psi180',
        'source_id': 'nasa_army_rotor_ige_2015',
        'source_figure': FIGURE_SOURCE,
        'thrust_coefficient': '0.008000',
        'observation_azimuth_deg': '180.000',
        'radial_station_r_over_R': f'{r:.6f}',
        'rotor_height_z_over_R': f'{z:.6f}',
        'probe_height_h_over_R': f'{h:.6f}',
        'mean_radial_outwash_velocity_over_Vh': f'{value:.6f}',
        'digitization_uncertainty_abs': '0.080000',
        'pixel_x': f'{left + value/2.0*(right-left):.3f}',
        'pixel_y': f'{y:.3f}',
        'extraction_method': 'shape_preserving_reconstruction_from_primary_markers',
        'quality_flag': 'author_reconstructed_occluded_marker',
        'measurement_kind': 'measured_marker_digitized',
        'notes': 'Black marker fully obscured in primary Figure 10; reconstructed from same-series neighboring primary markers.',
    }
####

records = [observations[(r, z, h)] for r in RADII for z in HEIGHTS for h in PROBES if not (r == 1.0 and h == 0.348)]

if len(records) != 355:
    raise SystemExit(f'Expected 355 rows, got {len(records)}')
####
keys = [(r['radial_station_r_over_R'], r['rotor_height_z_over_R'], r['probe_height_h_over_R']) for r in records]
if len(set(keys)) != len(keys):
    raise SystemExit('Duplicate radial/rotor/probe keys')
####
if any(not (0 <= float(r['mean_radial_outwash_velocity_over_Vh']) <= 2.0) for r in records):
    raise SystemExit('Digitized velocity outside plotted axis range')
####

BASE.mkdir(parents=True, exist_ok=True)
DATA.mkdir(parents=True, exist_ok=True)
EXCERPTS.mkdir(parents=True, exist_ok=True)
figure_copy = EXCERPTS / 'rw_ige_001_nasa_tm_2016_219008_figure10.png'
figure_copy.write_bytes(FIGURE_PATH.read_bytes())
csv_path = DATA / 'rw_ige_001_velocity_profiles.csv'
with csv_path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=FIELDNAMES)
    writer.writeheader()
    writer.writerows(records)
####

peak_rows = []
for z in HEIGHTS:
    subset = [r for r in records if float(r['rotor_height_z_over_R']) == z]
    peak = max(subset, key=lambda r: float(r['mean_radial_outwash_velocity_over_Vh']))
    peak_rows.append({
        'benchmark_id': 'RW-IGE-001',
        'case_id': 'rw_ige_001_ct0p008_psi180',
        'rotor_height_z_over_R': f'{z:.6f}',
        'peak_mean_radial_outwash_velocity_over_Vh': peak['mean_radial_outwash_velocity_over_Vh'],
        'peak_radial_station_r_over_R': peak['radial_station_r_over_R'],
        'peak_probe_height_h_over_R': peak['probe_height_h_over_R'],
        'digitization_uncertainty_abs': peak['digitization_uncertainty_abs'],
        'quality_flag': peak['quality_flag'],
    })
####
peak_path = DATA / 'rw_ige_001_profile_peaks.csv'
with peak_path.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=tuple(peak_rows[0]))
    writer.writeheader()
    writer.writerows(peak_rows)
####

quality_counts: dict[str, int] = {}
for r in records:
    quality_counts[r['quality_flag']] = quality_counts.get(r['quality_flag'], 0) + 1
####
metadata = {
    'digitization_id': 'rw_ige_001_velocity_profiles_primary_v1',
    'digitization_script_sha256': sha256(Path(__file__)),
    'benchmark_id': 'RW-IGE-001',
    'case_id': 'rw_ige_001_ct0p008_psi180',
    'status': 'primary_figure10_digitized_ground_pressure_pending',
    'primary_source': {
        'title': 'Experimental Investigation of Rotorcraft Outwash in Ground Effect',
        'authors': ['P. E. Tanner', 'A. D. Overmeyer', 'L. N. Jenkins', 'C.-S. Yao', 'S. M. Bartram'],
        'report_identifier': REPORT,
        'ntrs_record': NTRS,
        'original_figure': 'Figure 10',
        'printed_page': 19,
        'rights_notice': 'NASA NTRS reports Public Use Permitted; the report identifies itself as a U.S. Government work not subject to copyright protection in the U.S.; AMRDEC Public Release Control Number PR1615.',
        'source_pdf_sha256': PDF_SHA256,
        'source_figure_raster_sha256': FIGURE_SHA256,
        'source_figure_raster_shape_px': [1430, 1221],
    },
    'supersedes': {
        'digitization_id': 'rw_ige_001_velocity_profiles_v1',
        'prior_source': 'Jacob et al. (2025), secondary Figure 7 reproduction',
        'note': 'Values in this revision were digitized from the NASA primary Figure 10, not copied from the secondary-derived CSV.',
    },
    'test_condition': {
        'thrust_coefficient': 0.008,
        'observation_azimuth_deg': 180.0,
        'velocity_normalization': 'V_h, the ideal hover induced velocity, per the primary report nomenclature.',
    },
    'coordinates': {
        'radial_stations_r_over_R': list(RADII),
        'rotor_heights_z_over_R_as_plotted': list(HEIGHTS),
        'probe_heights_h_over_R': list(PROBES),
        'x_axis_range_velocity_over_Vh': [0.0, 2.0],
        'y_axis_range_h_over_R': [0.0, 0.4],
        'missing_plotted_marker': {
            'radial_station_r_over_R': 1.0,
            'probe_height_h_over_R': 0.348,
            'applies_to_all_rotor_height_series': True,
        },
    },
    'panel_axis_calibration_px': [
        {'radial_station_r_over_R': r, 'left': PANELS[r][0], 'right': PANELS[r][1], 'top': PANELS[r][2], 'bottom': PANELS[r][3]}
        for r in RADII
    ],
    'series_colors_rgb': {f'{z:.2f}': list(color) if color is not None else [0, 0, 0] for z, color in SERIES.items()},
    'method': {
        'colored_markers': 'Primary figure raster: chroma-mask each colored series and take the median x coordinate in a +/-3 px band around each expected probe height; axis calibration is recorded above.',
        'black_markers': 'Primary figure raster: locate the hollow-square outline with a 15x15 px ring score; remove the black plot baseline from the search mask.',
        'connecting_curves': 'Not treated as independent measurements; only source plot markers are digitized.',
        'reconstructions': [
            {'radial_station_r_over_R': 1.8, 'rotor_height_z_over_R': 1.5, 'probe_height_h_over_R': 0.137, 'method': 'shape-preserving cubic interpolation from neighboring primary-source black markers'}
        ],
        'left_axis_censoring': 'Markers hidden at or beyond Vr/Vh=0 are retained at the plotted lower bound and flagged edge-clipped.',
    },
    'uncertainty_model': {
        'digitized_marker_abs_velocity_over_Vh': 0.04,
        'overlap_or_edge_clipped_abs_velocity_over_Vh': 0.06,
        'author_reconstructed_abs_velocity_over_Vh': 0.08,
        'scope': 'Digitization uncertainty only; instrument uncertainty is reported separately in the primary study/configuration and is not combined here.',
    },
    'record_count': len(records),
    'quality_flag_counts': quality_counts,
    'ground_pressure_status': {
        'status': 'pending_primary_or_high_resolution_figure_acquisition',
        'reason': 'This member covers Figure 10 velocity profiles only; ground-pressure profiles are not digitized.',
    },
    'limitations': [
        'This is a digitization of published Figure 10 markers, not raw experimental data.',
        'One black marker is occluded and reconstructed; the row is explicitly flagged.',
        'Markers at the left plot boundary are censored at the plotted lower bound.',
        'Digitization uncertainty is separate from experiment/instrument uncertainty.',
    ],
    'peak_summary_definition': 'The peak table records the maximum among digitized markers at the plotted probe heights; it is a sampled maximum, not a continuous radial or vertical extremum.',
    'primary_text_consistency_note': 'The report prose says peak mean outwash occurs around r/R=1.7-1.8 regardless of rotor height. In the digitized Figure 10 samples, z/R=2.09 has its highest sampled marker at r/R=1.5. Preserve this apparent figure/prose discrepancy; do not treat the sparse-marker peak summary as a resolved continuous maximum.',
    'retrieval_date_utc': '2026-11-16',
}
metadata_path = DATA / 'rw_ige_001_digitization_metadata.json'
metadata_path.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')

readme = BASE / 'README.md'
readme.write_text(
    '# RW-IGE-001 primary-source digitization candidate v1\n\n'
    'This isolated supplement contains only the Figure 10 velocity-profile member, its provenance/uncertainty metadata, the derived peak table, and the primary figure raster extracted from the NASA report. It does not contain the wider Version 8 archive or any of its other members.\n\n'
    'Source: P. E. Tanner et al., “Experimental Investigation of Rotorcraft Outwash in Ground Effect,” NASA/TM-2016-219008, Figure 10, printed page 19. [NASA NTRS record](https://ntrs.nasa.gov/citations/20160006428); [official report PDF](https://ntrs.nasa.gov/api/citations/20160006428/downloads/20160006428.pdf). The record reports Public Use Permitted; the report states it is a U.S. Government work not subject to copyright protection in the U.S. Preserve this citation and the evidence limitations with redistributed copies.\n\n'
    'The CSV contains 355 plotted-marker records (353 detected markers and two special cases: one left-axis-censored marker represented at its plotted lower bound, plus one occluded black marker reconstructed from neighboring primary-source points). The exact quality flag counts are in the metadata. These are figure digitizations, not raw data. The quoted uncertainty covers digitization only and does not combine experimental instrument uncertainty. Ground-pressure profiles remain absent.\n\n'
    'The peak table reports maxima among the plotted marker samples only, not continuous extrema. The report prose summarizes peaks at r/R=1.7-1.8 independent of rotor height, while the z/R=2.09 Figure 10 sampled maximum is at r/R=1.5; this apparent source figure/prose discrepancy remains unresolved and must be retained as a limitation.\n\n'
    'To reproduce, extract the embedded Figure 10 image from PDF page 19 with Poppler `pdfimages -f 19 -l 19 -png REPORT.pdf figure10`; then run this script with `--pdf REPORT.pdf --figure-image figure10-000.png --output-dir OUTPUT_DIR`. The script checks both source hashes.\n\n'
    'The ZIP bundle uses stored entries and normalized timestamps/permissions so identical inputs reproduce the same archive bytes.\n\n'
    f'Primary report PDF SHA-256: `{PDF_SHA256}`. Extracted Figure 10 raster SHA-256: `{FIGURE_SHA256}`.\n',
    encoding='utf-8',
)

# Include the exact script used to generate this member for review and replay.
SCRIPT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
SCRIPT_OUTPUT.write_bytes(Path(__file__).read_bytes())

# Create a small, isolated, byte-reproducible archive; do not repack the wider
# V8 corpus.  Stored entries avoid zlib-version differences, while normalized
# timestamps and file permissions keep ZIP metadata stable across replays.
with ZipFile(ZIP_PATH, 'w', compression=ZIP_STORED) as zf:
    for p in sorted(BASE.rglob('*')):
        if p.is_file():
            info = ZipInfo(
                p.relative_to(BASE).as_posix(),
                date_time=(1980, 1, 1, 0, 0, 0),
            )
            info.compress_type = ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            zf.writestr(info, p.read_bytes())
        ####
    ####
####

print('candidate_dir', BASE)
print('candidate_zip', ZIP_PATH)
print('candidate_zip_sha256', sha256(ZIP_PATH))
print('csv_sha256', sha256(csv_path), 'bytes', csv_path.stat().st_size)
print('metadata_sha256', sha256(metadata_path))
print('quality_counts', json.dumps(quality_counts, sort_keys=True))
print('peaks')
for row in peak_rows:
    print(row['rotor_height_z_over_R'], row['peak_radial_station_r_over_R'], row['peak_mean_radial_outwash_velocity_over_Vh'], row['peak_probe_height_h_over_R'], row['quality_flag'])
####
