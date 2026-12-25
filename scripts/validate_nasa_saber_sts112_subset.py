#!/usr/bin/env python3
"""Verify the public SABER orbit file and screen the STS-112 H2O-radiance scan."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any

import numpy as np
from scipy.io import netcdf_file


SOURCE_FILE = "SABER_L1B_2002281_04507_02.0.nc.gz"
SOURCE_URL = (
    "https://cdaweb.gsfc.nasa.gov/pub/data/timed/saber/level1b_netCDF/"
    "2002/281/" + SOURCE_FILE
)
SOURCE_SHA1 = "46bb5eddd0235e88cb112321c437bc0bfac820d3"
ORBIT = "04507"
EVENT_NUMBER = 42
CHANNEL_NAME = "H2O"
PLUME_THRESHOLD_W_M2_SR = 8.0e-5
PUBLISHED_MEAN_NOISE_W_M2_SR = 2.1e-5
PEAK_ALTITUDE_MIN_KM = 94.0
PEAK_ALTITUDE_MAX_KM = 130.0
MINIMUM_FINITE_THICKNESS_KM = 2.0
LAUNCH_TIME_UTC = datetime(2002, 10, 7, 19, 45, 51, 18_000, tzinfo=timezone.utc)


def _decode(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("ascii", errors="replace").rstrip("\x00 ")
    ####
    return str(value)
####


def _scalar_text(dataset: Any, name: str) -> str:
    value = dataset._attributes.get(name)
    if value is None:
        raise ValueError(f"missing NetCDF global attribute {name!r}")
    ####
    return _decode(value)
####


def _digest(path: Path, algorithm: str) -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
        ####
    ####
    return hasher.hexdigest()
####


def _threshold_component(mask: np.ndarray, peak_index: int) -> np.ndarray:
    if not mask[peak_index]:
        return np.array([], dtype=np.int64)
    ####
    start = peak_index
    stop = peak_index + 1
    while start > 0 and mask[start - 1]:
        start -= 1
    ####
    while stop < mask.size and mask[stop]:
        stop += 1
    ####
    return np.arange(start, stop, dtype=np.int64)
####


def build_report(source_path: Path) -> dict[str, Any]:
    if source_path.name != SOURCE_FILE:
        raise ValueError(f"expected source file {SOURCE_FILE!r}, got {source_path.name!r}")
    ####

    source_sha1 = _digest(source_path, "sha1")
    source_sha256 = _digest(source_path, "sha256")
    if source_sha1 != SOURCE_SHA1:
        raise ValueError(f"archive SHA-1 mismatch: expected {SOURCE_SHA1}, got {source_sha1}")
    ####

    with tempfile.TemporaryDirectory(prefix="saber-sts112-") as temporary_directory:
        netcdf_path = Path(temporary_directory) / "orbit.nc"
        with gzip.open(source_path, "rb") as compressed, netcdf_path.open("wb") as expanded:
            while block := compressed.read(1024 * 1024):
                expanded.write(block)
            ####
        ####

        with netcdf_file(netcdf_path, "r", mmap=False) as dataset:
            metadata = {
                name: _scalar_text(dataset, name)
                for name in (
                    "Title",
                    "Data_Product_Type",
                    "Mission",
                    "Software_Version",
                    "Calibration_Version",
                    "Product_Format_Version",
                    "Data_Product_Version",
                    "Filename",
                    "Orbitnumber",
                    "Data_Start_Time",
                    "Data_End_Time",
                )
            }
            if metadata["Mission"] != "TIMED":
                raise ValueError(f"unexpected mission {metadata['Mission']!r}")
            ####
            if metadata["Orbitnumber"].zfill(5) != ORBIT:
                raise ValueError(f"unexpected orbit number {metadata['Orbitnumber']!r}")
            ####
            if metadata["Filename"] != SOURCE_FILE.removesuffix(".gz"):
                raise ValueError(f"unexpected NetCDF filename {metadata['Filename']!r}")
            ####

            variables = dataset.variables
            channel_names = [b"".join(row.tolist()).decode("ascii").strip() for row in variables["ChannelName"][:]]
            if CHANNEL_NAME not in channel_names:
                raise ValueError(f"channel {CHANNEL_NAME!r} is absent: {channel_names!r}")
            ####
            channel_index = channel_names.index(CHANNEL_NAME)

            event_numbers = variables["event"][:].astype(np.int64)
            event_matches = np.flatnonzero(event_numbers == EVENT_NUMBER)
            if event_matches.size != 1:
                raise ValueError(f"expected one event {EVENT_NUMBER}, found {event_matches.size}")
            ####
            event_index = int(event_matches[0])
            dates = variables["date"][:].astype(np.int64)
            if int(dates[event_index]) != 2002281:
                raise ValueError(f"event date mismatch: {int(dates[event_index])}")
            ####

            altitude = variables["tpaltitude"][event_index].astype(np.float64)
            radiance = variables["Rad"][event_index, :, channel_index].astype(np.float64)
            time_msec = variables["time"][event_index].astype(np.float64)
            latitude = variables["tplatitude"][event_index].astype(np.float64)
            longitude = variables["tplongitude"][event_index].astype(np.float64)
            fill_value = float(variables["Rad"]._attributes.get("_FillValue", -999.0))
            valid = (
                np.isfinite(altitude)
                & np.isfinite(radiance)
                & np.isfinite(time_msec)
                & np.isfinite(latitude)
                & np.isfinite(longitude)
                & (altitude > 0.0)
                & (radiance != fill_value)
                & (radiance >= 0.0)
                & (time_msec >= 0.0)
            )
            in_search_band = valid & (altitude >= PEAK_ALTITUDE_MIN_KM) & (altitude <= PEAK_ALTITUDE_MAX_KM)
            if not np.any(in_search_band):
                raise ValueError("event has no valid H2O radiance samples in the plume search altitude range")
            ####
            candidate_indices = np.flatnonzero(in_search_band)
            peak_index = int(candidate_indices[np.argmax(radiance[candidate_indices])])
            threshold_mask = valid & (altitude > PEAK_ALTITUDE_MIN_KM) & (radiance > PLUME_THRESHOLD_W_M2_SR)
            component = _threshold_component(threshold_mask, peak_index)
            if component.size == 0:
                raise ValueError("event peak does not exceed the published plume-detection threshold")
            ####

            peak_altitude = float(altitude[peak_index])
            peak_radiance = float(radiance[peak_index])
            peak_window = valid & (np.abs(altitude - peak_altitude) <= 1.0)
            peak_window_indices = np.flatnonzero(peak_window)
            if peak_window_indices.size == 0:
                raise ValueError("no valid measurements bracket the peak altitude")
            ####
            component_altitude = altitude[component]
            component_thickness = float(np.max(component_altitude) - np.min(component_altitude))
            window_radiance_minimum = float(np.min(radiance[peak_window_indices]))
            year = int(dates[event_index]) // 1000
            day_of_year = int(dates[event_index]) % 1000
            sample_time = datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(
                days=day_of_year - 1,
                milliseconds=float(time_msec[peak_index]),
            )
            elapsed_hours = (sample_time - LAUNCH_TIME_UTC).total_seconds() / 3600.0
            mode = int(variables["mode"][event_index])
            channel_radiance_units = _decode(variables["Rad"]._attributes.get("units", ""))
            sigma_value = float(variables["sigma"][channel_index])
            sigma_attributes = {key: _decode(value) for key, value in variables["sigma"]._attributes.items()}
        ####
    ####

    return {
        "schema_id": "nasa-saber-sts112-signature-screen@1",
        "source_id": "timed_saber_sts112_orbit_04507",
        "status": "source-bound radiance screen; no provider comparison accepted",
        "source": {
            "dataset_id": "TIMED_L1BV20_SABER",
            "dataset_description": "TIMED/SABER Level 1B calibrated radiance profiles",
            "archive_file_url": SOURCE_URL,
            "archive_checksum_manifest_url": SOURCE_URL.rsplit("/", 1)[0] + "/SHA1SUM",
            "archive_sha1_expected": SOURCE_SHA1,
            "archive_sha1_computed": source_sha1,
            "archive_sha1_verified": source_sha1 == SOURCE_SHA1,
            "archive_sha256_computed": source_sha256,
            "compressed_size_bytes": source_path.stat().st_size,
            "netcdf_global_metadata": metadata,
            "paper_record_url": "https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2003GL017627",
            "archive_terms": "Publicly released NASA/SPDF science-data archive; asset-specific redistribution terms were not separately reviewed for this screen.",
        },
        "launch_reference": {
            "mission": "STS-112",
            "launch_time_utc": LAUNCH_TIME_UTC.isoformat().replace("+00:00", "Z"),
            "launch_time_source": "NASA STS-112 engineering photographic analysis; launch day 2002-10-07, day-of-year 280, 19:45:51.018 UTC.",
            "official_launch_record_url": "https://ntrs.nasa.gov/api/citations/20060013429/downloads/20060013429.pdf",
            "paper_table_note": "The 2003 paper's Table 2 prints 'Oct 6, 19:46 UT'; the NASA launch record and the paper's surrounding text say Oct 7. The measured orbit time and reported 5.7-hour delta agree with Oct 7.",
            "source_paper_reported_elapsed_hours": 5.7,
            "computed_elapsed_hours": elapsed_hours,
        },
        "measurement": {
            "orbit_number": ORBIT,
            "orbit_date_yyyyddd": int(dates[event_index]),
            "event_number": EVENT_NUMBER,
            "event_index_zero_based": event_index,
            "scan_mode": "down" if mode == 0 else "up" if mode == 1 else f"unknown:{mode}",
            "channel_name": CHANNEL_NAME,
            "channel_index_zero_based": channel_index,
            "channel_center_wavelength_um": 6.812,
            "channel_5_percent_response_edges_um": [6.382, 7.305],
            "channel_response_source_url": "https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2023EA002999",
            "radiance_quantity": "broadband channel radiance; it is not wavelength-resolved spectral radiance or radiant intensity",
            "radiance_units": channel_radiance_units,
            "published_detection_threshold_w_m2_sr": PLUME_THRESHOLD_W_M2_SR,
            "published_mean_noise_level_w_m2_sr": PUBLISHED_MEAN_NOISE_W_M2_SR,
            "peak": {
                "time_utc": sample_time.isoformat().replace("+00:00", "Z"),
                "tangent_altitude_km": peak_altitude,
                "tangent_latitude_deg": float(latitude[peak_index]),
                "tangent_longitude_deg_east": float(longitude[peak_index]),
                "radiance_w_m2_sr": peak_radiance,
                "radiance_over_published_mean_noise": peak_radiance / PUBLISHED_MEAN_NOISE_W_M2_SR,
            },
            "threshold_component": {
                "sample_count": int(component.size),
                "first_array_index": int(component[0]),
                "last_array_index": int(component[-1]),
                "altitude_min_km": float(np.min(component_altitude)),
                "altitude_max_km": float(np.max(component_altitude)),
                "altitude_span_km": component_thickness,
                "minimum_radiance_within_peak_plus_minus_1km_w_m2_sr": window_radiance_minimum,
                "finite_2km_thickness_rule_passed": component_thickness >= MINIMUM_FINITE_THICKNESS_KM
                and window_radiance_minimum > PLUME_THRESHOLD_W_M2_SR,
            },
            "netcdf_sigma_channel_value": sigma_value,
            "netcdf_sigma_attributes": sigma_attributes,
            "sigma_interpretation": "The sigma variable has no units or descriptive attributes in this file; its 0.05 value is not interpreted as a radiance uncertainty.",
        },
        "eligibility": {
            "supports": [
                "reproduction of one published plume-detection event in the SABER H2O broadband channel",
                "a geolocated, time-stamped line-of-sight channel-radiance profile for a transported upper-atmosphere plume candidate",
            ],
            "does_not_support": [
                "near-nozzle shock-cell geometry or local exhaust-flow validation",
                "intrinsic spectral radiant intensity or a wavelength-resolved spectrum",
                "per-ray radiance or an FPA pixel/count comparison",
                "a source-provider comparison without atmospheric transport, H2O/O3 radiative transfer, limb geometry, and channel-response operators",
            ],
            "local_plume_threshold_screen_passed": True,
            "provider_comparison_created": False,
            "physical_validation_verified": False,
            "production_claim_allowed": False,
        },
    }
####


def main() -> int:
    repository = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True, help="downloaded official SABER orbit .nc.gz")
    parser.add_argument(
        "--output",
        type=Path,
        default=repository / "docs/validation/nasa_saber_sts112_orbit_04507_signature_candidate_v1.json",
        help="machine-readable source-screen output path",
    )
    arguments = parser.parse_args()
    report = build_report(arguments.file)
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(output, encoding="utf-8")
    print(f"wrote {arguments.output}")
    print(f"archive SHA-1 verified: {report['source']['archive_sha1_verified']}")
    print(f"H2O radiance peak: {report['measurement']['peak']['radiance_w_m2_sr']:.8g} W/m2/sr")
    print(f"threshold thickness rule passed: {report['measurement']['threshold_component']['finite_2km_thickness_rule_passed']}")
    return 0
####


if __name__ == "__main__":
    raise SystemExit(main())
####
