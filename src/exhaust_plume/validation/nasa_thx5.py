"""Integrity-checked access to the scoped NASA THX5 SMC020 measurements.

This module preserves the archive's PIV and Raman observations as separate
measurement products. The selectors expose a nearest recorded PIV plane or an
exact Raman station; neither selector interpolates or extrapolates. Loading
the dataset does not admit a flow source or establish physical validation.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

import numpy as np

__all__ = (
    "NASA_THX5_PIV_NEAREST_PLANE_OPERATOR_ID",
    "NASA_THX5_RAMAN_EXACT_STATION_OPERATOR_ID",
    "Thx5Dataset",
    "Thx5PivField",
    "Thx5PivPlane",
    "Thx5RamanPoint",
    "Thx5RamanProfileSet",
    "Thx5RamanStation",
    "load_nasa_thx5_subset",
    "parse_thx5_piv_ascii",
    "parse_thx5_raman_ascii",
)

NASA_THX5_PIV_NEAREST_PLANE_OPERATOR_ID = "op.measurement.nasa-thx5-piv-nearest-plane-v1"
NASA_THX5_RAMAN_EXACT_STATION_OPERATOR_ID = "op.measurement.nasa-thx5-raman-exact-station-v1"
NASA_THX5_NOZZLE_DIAMETER_M = 0.0508


class Thx5DataError(ValueError):
    """Raised when a THX5 archive, member, or measurement table is invalid."""
####


@dataclass(frozen=True, slots=True)
class Thx5PivPlane:
    """A recorded streamwise PIV plane selected without spatial interpolation."""

    requested_x_over_d: float
    measured_x_over_d: float
    coordinate_offset_over_d: float
    values: np.ndarray
    variable_names: tuple[str, ...]
    source_member: str
    source_sha256: str
    operator_id: str = NASA_THX5_PIV_NEAREST_PLANE_OPERATOR_ID

    def __post_init__(self) -> None:
        values = np.asarray(self.values, dtype=float)
        if values.ndim != 2 or values.shape[1] != len(self.variable_names):
            raise ValueError("PIV plane values must match the declared variable columns")
        ####
        if not np.isfinite(values).all():
            raise ValueError("PIV plane values must be finite")
        ####
        values.setflags(write=False)
        object.__setattr__(self, "values", values)
    ####

    @property
    def row_count(self) -> int:
        return int(self.values.shape[0])
    ####

    def column(self, variable_name: str) -> np.ndarray:
        """Return a read-only source-unit column by its exact archive label."""

        try:
            index = self.variable_names.index(variable_name)
        except ValueError as error:
            raise KeyError(variable_name) from error
        ####
        result = self.values[:, index]
        result.setflags(write=False)
        return result
    ####
####


@dataclass(frozen=True, slots=True)
class Thx5PivField:
    """The original PIV numeric matrix with source column names and lineage."""

    values: np.ndarray
    variable_names: tuple[str, ...]
    source_member: str
    source_sha256: str
    diameter_m: float = NASA_THX5_NOZZLE_DIAMETER_M

    def __post_init__(self) -> None:
        values = np.asarray(self.values, dtype=float)
        if values.ndim != 2 or values.shape[1] != len(self.variable_names):
            raise ValueError("PIV field values must match the declared variable columns")
        ####
        if not np.isfinite(values).all():
            raise ValueError("PIV field values must be finite")
        ####
        if not isfinite(self.diameter_m) or self.diameter_m <= 0.0:
            raise ValueError("diameter_m must be finite and positive")
        ####
        values.setflags(write=False)
        object.__setattr__(self, "values", values)
    ####

    @property
    def row_count(self) -> int:
        return int(self.values.shape[0])
    ####

    def column(self, variable_name: str) -> np.ndarray:
        """Return a read-only source-unit column by its exact archive label."""

        try:
            index = self.variable_names.index(variable_name)
        except ValueError as error:
            raise KeyError(variable_name) from error
        ####
        result = self.values[:, index]
        result.setflags(write=False)
        return result
    ####

    def nearest_plane(self, requested_x_over_d: float) -> Thx5PivPlane:
        """Select the nearest recorded PIV plane and report its actual location.

        The requested position must lie inside the measured streamwise interval.
        The selected plane is never moved to the request coordinate; callers must
        compare predictions at ``measured_x_over_d`` and retain the reported
        offset.
        """

        request = _finite_real(requested_x_over_d, "requested_x_over_d")
        x_index = _column_index(self.variable_names, "X mm")
        measured_x_mm = self.values[:, x_index]
        recorded_x_mm = np.unique(measured_x_mm)
        request_x_mm = request * self.diameter_m * 1000.0
        if request_x_mm < recorded_x_mm[0] or request_x_mm > recorded_x_mm[-1]:
            raise ValueError("requested PIV plane lies outside measured streamwise coverage")
        ####
        selected_x_mm = float(recorded_x_mm[np.argmin(np.abs(recorded_x_mm - request_x_mm))])
        row_mask = np.isclose(measured_x_mm, selected_x_mm, rtol=0.0, atol=1.0e-9)
        plane_values = self.values[row_mask].copy()
        measured_x_over_d = selected_x_mm / (self.diameter_m * 1000.0)
        return Thx5PivPlane(
            requested_x_over_d=request,
            measured_x_over_d=measured_x_over_d,
            coordinate_offset_over_d=measured_x_over_d - request,
            values=plane_values,
            variable_names=self.variable_names,
            source_member=self.source_member,
            source_sha256=self.source_sha256,
        )
    ####
####


@dataclass(frozen=True, slots=True)
class Thx5RamanPoint:
    """One Raman radial measurement, retaining its reported reference values."""

    radius_over_d: float
    mean_value: float
    standard_deviation: float
    nozzle_reference: float
    ambient_reference: float
    shear_layer_reference: float

    def __post_init__(self) -> None:
        values = (
            self.radius_over_d,
            self.mean_value,
            self.standard_deviation,
            self.nozzle_reference,
            self.ambient_reference,
            self.shear_layer_reference,
        )
        if any(not isfinite(value) for value in values):
            raise ValueError("Raman measurements and references must be finite")
        ####
        if self.radius_over_d < 0.0 or self.standard_deviation < 0.0:
            raise ValueError("Raman radius and standard deviation must be nonnegative")
        ####
        if any(value <= 0.0 for value in values[1:2] + values[3:]):
            raise ValueError("Raman means and reference values must be positive")
        ####
    ####
####


@dataclass(frozen=True, slots=True)
class Thx5RamanStation:
    """One exact streamwise station in a Raman radial profile set."""

    x_over_d: float
    points: tuple[Thx5RamanPoint, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "points", tuple(self.points))
        if not self.points:
            raise ValueError("Raman station must contain at least one radial measurement")
        ####
        radii = tuple(point.radius_over_d for point in self.points)
        if any(not isfinite(radius) for radius in radii) or any(second <= first for first, second in zip(radii, radii[1:])):
            raise ValueError("Raman radial coordinates must be finite and strictly increasing")
        ####
    ####
####


@dataclass(frozen=True, slots=True)
class Thx5RamanProfileSet:
    """One measurement family; density and temperature remain independent."""

    measurement_name: str
    units: str
    variable_names: tuple[str, ...]
    stations: tuple[Thx5RamanStation, ...]
    source_member: str
    source_sha256: str
    operator_id: str = NASA_THX5_RAMAN_EXACT_STATION_OPERATOR_ID

    def __post_init__(self) -> None:
        object.__setattr__(self, "variable_names", tuple(self.variable_names))
        object.__setattr__(self, "stations", tuple(self.stations))
        if not self.measurement_name or not self.units or not self.stations:
            raise ValueError("Raman profile set requires a measurement, units, and stations")
        ####
        locations = tuple(station.x_over_d for station in self.stations)
        if any(not isfinite(location) or location <= 0.0 for location in locations) or any(second <= first for first, second in zip(locations, locations[1:])):
            raise ValueError("Raman axial stations must be finite and strictly increasing")
        ####
    ####

    def exact_station(self, x_over_d: float, *, tolerance: float = 1.0e-9) -> Thx5RamanStation:
        """Return a recorded station only; no axial interpolation is performed."""

        requested = _finite_real(x_over_d, "x_over_d")
        tolerance = _finite_real(tolerance, "tolerance")
        if tolerance < 0.0:
            raise ValueError("tolerance must be finite and nonnegative")
        ####
        for station in self.stations:
            if abs(station.x_over_d - requested) <= tolerance:
                return station
            ####
        ####
        raise ValueError("requested Raman station is not present in the measurements")
    ####
####


@dataclass(frozen=True, slots=True)
class Thx5Dataset:
    """Integrity-checked source data with an explicit non-promotion ceiling."""

    case_id: str
    source_id: str
    source_record_url: str
    subset_sha256: str
    piv: Thx5PivField
    density: Thx5RamanProfileSet
    temperature: Thx5RamanProfileSet
    limitations: tuple[str, ...]

    @property
    def physical_validation_verified(self) -> bool:
        return False
    ####

    @property
    def production_claim_allowed(self) -> bool:
        return False
    ####

    def as_report(self) -> dict[str, Any]:
        first_plane = self.piv.nearest_plane(1.0)
        return {
            "schema_id": "nasa-thx5-loaded-dataset@1",
            "case_id": self.case_id,
            "source_id": self.source_id,
            "source_record_url": self.source_record_url,
            "subset_sha256": self.subset_sha256,
            "piv": {
                "source_member": self.piv.source_member,
                "source_sha256": self.piv.source_sha256,
                "row_count": self.piv.row_count,
                "nozzle_diameter_m": self.piv.diameter_m,
                "variable_names": list(self.piv.variable_names),
                "nearest_x_over_d_1_plane": {
                    "operator_id": first_plane.operator_id,
                    "measured_x_over_d": first_plane.measured_x_over_d,
                    "coordinate_offset_over_d": first_plane.coordinate_offset_over_d,
                    "row_count": first_plane.row_count,
                },
            },
            "raman": {
                profile.measurement_name: {
                    "source_member": profile.source_member,
                    "source_sha256": profile.source_sha256,
                    "units": profile.units,
                    "station_x_over_d": [station.x_over_d for station in profile.stations],
                    "radial_point_counts": [len(station.points) for station in profile.stations],
                    "operator_id": profile.operator_id,
                }
                for profile in (self.density, self.temperature)
            },
            "limitations": list(self.limitations),
            "matched_provider_comparison_created": False,
            "source_profile_admitted": False,
            "physical_validation_verified": False,
            "production_claim_allowed": False,
        }
    ####
####


def parse_thx5_piv_ascii(
    payload: bytes,
    *,
    source_member: str,
    source_sha256: str,
    diameter_m: float = NASA_THX5_NOZZLE_DIAMETER_M,
) -> Thx5PivField:
    """Parse the original Tecplot-style point field without changing its values."""

    if not isinstance(payload, bytes) or not payload:
        raise Thx5DataError("PIV payload must be non-empty bytes")
    ####
    try:
        header, numeric_payload = payload.split(b"\n", 1)
        header_text = header.decode("ascii")
        numeric_text = numeric_payload.decode("ascii")
    except (UnicodeDecodeError, ValueError) as error:
        raise Thx5DataError("PIV payload must contain an ASCII header and numeric rows") from error
    ####
    variables_match = re.search(r"VARIABLES\s*=\s*(.*?)\s+ZONE\b", header_text, re.IGNORECASE)
    dimensions_match = re.search(r"\bj\s*=\s*(\d+)\s*,\s*i\s*=\s*(\d+)", header_text, re.IGNORECASE)
    if variables_match is None or dimensions_match is None:
        raise Thx5DataError("PIV header must declare VARIABLES and point-grid dimensions")
    ####
    variable_names = tuple(re.findall(r'"([^"]+)"', variables_match.group(1)))
    if len(variable_names) < 3 or len(set(variable_names)) != len(variable_names):
        raise Thx5DataError("PIV header must contain unique variable names")
    ####
    expected_rows = int(dimensions_match.group(1)) * int(dimensions_match.group(2))
    try:
        flat = np.fromstring(numeric_text, dtype=float, sep=" ")
    except ValueError as error:
        raise Thx5DataError("PIV numeric table could not be parsed") from error
    ####
    expected_values = expected_rows * len(variable_names)
    if flat.size != expected_values:
        raise Thx5DataError(f"PIV table contains {flat.size} values; header declares {expected_values}")
    ####
    values = flat.reshape((expected_rows, len(variable_names)))
    if not np.isfinite(values).all():
        raise Thx5DataError("PIV table contains a non-finite value")
    ####
    if "X mm" not in variable_names or "Y mm" not in variable_names:
        raise Thx5DataError("PIV coordinate columns must retain the source X mm and Y mm labels")
    ####
    return Thx5PivField(
        values=values,
        variable_names=variable_names,
        source_member=source_member,
        source_sha256=source_sha256,
        diameter_m=diameter_m,
    )
####


def parse_thx5_raman_ascii(
    payload: bytes,
    *,
    source_member: str,
    source_sha256: str,
) -> Thx5RamanProfileSet:
    """Parse one original Raman radial-profile file, preserving each station."""

    if not isinstance(payload, bytes) or not payload:
        raise Thx5DataError("Raman payload must be non-empty bytes")
    ####
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as error:
        raise Thx5DataError("Raman payload must be ASCII") from error
    ####
    if not lines:
        raise Thx5DataError("Raman payload is empty")
    ####
    variables_match = re.search(r"VARIABLES\s*=\s*(.*)$", lines[0], re.IGNORECASE)
    if variables_match is None:
        raise Thx5DataError("Raman header must declare VARIABLES")
    ####
    variable_names = tuple(re.findall(r'"([^"]+)"', variables_match.group(1)))
    if len(variable_names) != 7 or len(set(variable_names)) != len(variable_names):
        raise Thx5DataError("Raman header must declare seven unique measurement columns")
    ####
    lowered = variable_names[2].lower()
    if "density" in lowered:
        measurement_name = "density"
    elif "temperature" in lowered:
        measurement_name = "temperature"
    else:
        raise Thx5DataError("Raman mean column must identify density or temperature")
    ####
    units_match = re.search(r"\[([^\]]+)\]", variable_names[2])
    if units_match is None:
        raise Thx5DataError("Raman mean column must retain its source units")
    ####
    units = units_match.group(1)

    raw_stations: list[tuple[float, list[tuple[float, ...]]]] = []
    station_x_over_d: float | None = None
    station_rows: list[tuple[float, ...]] = []
    for line_number, line in enumerate(lines[1:], start=2):
        content = line.strip()
        if not content:
            continue
        ####
        if content.upper().startswith("ZONE"):
            if station_x_over_d is not None:
                raw_stations.append((station_x_over_d, station_rows))
            ####
            zone_match = re.search(r"\bx/D\s*=\s*([+\-0-9.eE]+)", content, re.IGNORECASE)
            if zone_match is None:
                raise Thx5DataError(f"Raman zone on line {line_number} has no x/D value")
            ####
            station_x_over_d = float(zone_match.group(1))
            station_rows = []
            continue
        ####
        if station_x_over_d is None:
            raise Thx5DataError(f"Raman data row precedes the first ZONE on line {line_number}")
        ####
        try:
            row = tuple(float(value) for value in content.split())
        except ValueError as error:
            raise Thx5DataError(f"Raman row on line {line_number} is not numeric") from error
        ####
        if len(row) != 7 or not all(isfinite(value) for value in row):
            raise Thx5DataError(f"Raman row on line {line_number} must contain seven finite values")
        ####
        if abs(row[0] - station_x_over_d) > 1.0e-8:
            raise Thx5DataError(f"Raman row x/D does not match its zone on line {line_number}")
        ####
        station_rows.append(row)
    ####
    if station_x_over_d is not None:
        raw_stations.append((station_x_over_d, station_rows))
    ####
    if not raw_stations:
        raise Thx5DataError("Raman payload contains no stations")
    ####

    stations: list[Thx5RamanStation] = []
    for x_over_d, rows in raw_stations:
        if not rows:
            raise Thx5DataError(f"Raman station x/D={x_over_d} contains no radial measurements")
        ####
        try:
            points = tuple(
                Thx5RamanPoint(
                    radius_over_d=row[1],
                    mean_value=row[2],
                    standard_deviation=row[3],
                    nozzle_reference=row[4],
                    ambient_reference=row[5],
                    shear_layer_reference=row[6],
                )
                for row in rows
            )
            stations.append(Thx5RamanStation(x_over_d=x_over_d, points=points))
        except ValueError as error:
            raise Thx5DataError(f"invalid Raman station x/D={x_over_d}: {error}") from error
        ####
    ####
    try:
        return Thx5RamanProfileSet(
            measurement_name=measurement_name,
            units=units,
            variable_names=variable_names,
            stations=tuple(stations),
            source_member=source_member,
            source_sha256=source_sha256,
        )
    except ValueError as error:
        raise Thx5DataError(str(error)) from error
    ####
####


def load_nasa_thx5_subset(
    subset_zip_path: str | Path,
    validation_manifest_path: str | Path,
) -> Thx5Dataset:
    """Verify the supplement and original members, then parse the PIV/Raman data."""

    subset_path = Path(subset_zip_path)
    manifest_path = Path(validation_manifest_path)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Thx5DataError(f"could not read THX5 validation manifest: {error}") from error
    ####
    if manifest.get("schema_id") != "nasa-thx5-validation-candidate@1":
        raise Thx5DataError("unsupported THX5 validation-manifest schema")
    ####
    if manifest.get("source_profile_admitted") is not False:
        raise Thx5DataError("THX5 manifest must keep source_profile_admitted false")
    ####
    if manifest.get("physical_validation_verified") is not False:
        raise Thx5DataError("THX5 manifest must keep physical_validation_verified false")
    ####
    if manifest.get("production_claim_allowed") is not False:
        raise Thx5DataError("THX5 manifest must keep production_claim_allowed false")
    ####
    try:
        subset_bytes = subset_path.read_bytes()
    except OSError as error:
        raise Thx5DataError(f"could not read THX5 subset: {error}") from error
    ####
    subset_sha256 = hashlib.sha256(subset_bytes).hexdigest()
    if subset_sha256 != manifest.get("subset_sha256"):
        raise Thx5DataError("THX5 subset SHA-256 does not match its validation manifest")
    ####
    if len(subset_bytes) != manifest.get("subset_size_bytes"):
        raise Thx5DataError("THX5 subset size does not match its validation manifest")
    ####

    try:
        archive = ZipFile(subset_path)
    except (OSError, BadZipFile) as error:
        raise Thx5DataError(f"THX5 subset is not a readable ZIP archive: {error}") from error
    ####
    with archive:
        infos = archive.infolist()
        names = tuple(info.filename for info in infos)
        if len(names) != len(set(names)):
            raise Thx5DataError("THX5 subset contains duplicate ZIP member names")
        ####
        member_records = manifest.get("members")
        if not isinstance(member_records, list) or len(member_records) != manifest.get("member_count"):
            raise Thx5DataError("THX5 manifest member list is inconsistent")
        ####
        expected_member_hashes: dict[str, str] = {}
        member_payloads: dict[str, bytes] = {}
        for record in member_records:
            if not isinstance(record, dict):
                raise Thx5DataError("THX5 manifest member record must be an object")
            ####
            member_name = record.get("package_path")
            expected_hash = record.get("sha256")
            expected_size = record.get("size_bytes")
            if not isinstance(member_name, str) or not isinstance(expected_hash, str):
                raise Thx5DataError("THX5 manifest member identity is invalid")
            ####
            if member_name not in names or member_name in expected_member_hashes:
                raise Thx5DataError(f"THX5 archive member is missing or duplicated: {member_name}")
            ####
            payload = archive.read(member_name)
            if len(payload) != expected_size:
                raise Thx5DataError(f"THX5 member size mismatch: {member_name}")
            ####
            if hashlib.sha256(payload).hexdigest() != expected_hash:
                raise Thx5DataError(f"THX5 member SHA-256 mismatch: {member_name}")
            ####
            expected_member_hashes[member_name] = expected_hash
            member_payloads[member_name] = payload
        ####
        checksum_payload = archive.read("checksums.sha256").decode("ascii")
        packaged_hashes: dict[str, str] = {}
        for line in checksum_payload.splitlines():
            if not line.strip():
                continue
            ####
            try:
                digest, member_name = line.split("  ", 1)
            except ValueError as error:
                raise Thx5DataError("THX5 checksums.sha256 has an invalid row") from error
            ####
            packaged_hashes[member_name] = digest
        ####
        if packaged_hashes != expected_member_hashes:
            raise Thx5DataError("THX5 packaged checksum list does not match the validation manifest")
        ####
    ####

    if len(expected_member_hashes) != 5:
        raise Thx5DataError("THX5 selected dataset requires exactly five verified source members")
    ####
    piv_candidates = [name for name in member_payloads if "/Streamwise_PIV/" in name]
    density_candidates = [name for name in member_payloads if "/Density/" in name]
    temperature_candidates = [name for name in member_payloads if "/Temperature/" in name]
    if (len(piv_candidates), len(density_candidates), len(temperature_candidates)) != (1, 1, 1):
        raise Thx5DataError("THX5 manifest must identify one streamwise PIV and two Raman members")
    ####
    piv_name = piv_candidates[0]
    density_name = density_candidates[0]
    temperature_name = temperature_candidates[0]
    return Thx5Dataset(
        case_id=str(manifest["case_id"]),
        source_id=str(manifest["source_id"]),
        source_record_url=str(manifest["source_record_url"]),
        subset_sha256=subset_sha256,
        piv=parse_thx5_piv_ascii(
            member_payloads[piv_name],
            source_member=piv_name,
            source_sha256=expected_member_hashes[piv_name],
        ),
        density=parse_thx5_raman_ascii(
            member_payloads[density_name],
            source_member=density_name,
            source_sha256=expected_member_hashes[density_name],
        ),
        temperature=parse_thx5_raman_ascii(
            member_payloads[temperature_name],
            source_member=temperature_name,
            source_sha256=expected_member_hashes[temperature_name],
        ),
        limitations=tuple(str(item) for item in manifest["limitations"]),
    )
####


def _column_index(variable_names: tuple[str, ...], variable_name: str) -> int:
    try:
        return variable_names.index(variable_name)
    except ValueError as error:
        raise ValueError(f"PIV field does not contain {variable_name!r}") from error
    ####
####


def _finite_real(value: float, field_name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value,
        (int, float, np.integer, np.floating),
    ):
        raise TypeError(f"{field_name} must be a real number and must not be a boolean")
    ####
    numeric = float(value)
    if not isfinite(numeric):
        raise ValueError(f"{field_name} must be finite")
    ####
    return numeric
####
