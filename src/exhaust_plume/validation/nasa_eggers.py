"""Integrity-checked access to NASA Eggers axisymmetric jet measurements.

The reader preserves the source's nondimensional tables and exact measured
stations. It does not fill the missing centerline or radial-velocity data,
construct a nozzle profile, or admit a physical source.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

__all__ = (
    "EGGERS_AXIAL_COLUMNS",
    "EGGERS_PROFILE_COLUMNS",
    "EggersAxialTable",
    "EggersDataset",
    "EggersDataError",
    "EggersProfileStation",
    "load_nasa_eggers_subset",
    "parse_eggers_axial_ascii",
    "parse_eggers_profile_ascii",
)

EGGERS_AXIAL_COLUMNS = ("x", "U", "r5")
EGGERS_PROFILE_COLUMNS = ("r", "u", "u/U", "rho*u", "rho*u*r", "rho*u^2*r")
_EGGERS_AXIAL_MEMBER = "source_members/axial.dat"
_EGGERS_PROFILE_MEMBER = "source_members/profile.dat"
_PROFILE_STATION = re.compile(r"^\s*x\s*=\s*([-+0-9.eE]+)\s+r5\s*=\s*([-+0-9.eE]+)\s*$")


class EggersDataError(ValueError):
    """Raised when the Eggers archive, manifest, or a measurement table is invalid."""
####


@dataclass(frozen=True, slots=True)
class EggersAxialTable:
    """Dimensionless axial centerline velocity and jet-width table."""

    columns: tuple[str, ...]
    rows: tuple[tuple[float, ...], ...]

    def __post_init__(self) -> None:
        columns = tuple(self.columns)
        rows = tuple(tuple(_finite_real(value, "axial table value") for value in row) for row in self.rows)
        if columns != EGGERS_AXIAL_COLUMNS or not rows:
            raise ValueError("Eggers axial table has an unexpected schema or no rows")
        ####
        if any(len(row) != len(columns) or any(not isfinite(value) for value in row) for row in rows):
            raise ValueError("Eggers axial rows must contain finite values for every column")
        ####
        if any(second[0] <= first[0] for first, second in zip(rows, rows[1:])):
            raise ValueError("Eggers axial x/R stations must be strictly increasing")
        ####
        if any(row[1] <= 0.0 or row[2] <= 0.0 for row in rows):
            raise ValueError("Eggers centerline velocity and r5/R must be positive")
        ####
        object.__setattr__(self, "columns", columns)
        object.__setattr__(self, "rows", rows)
    ####

    @property
    def station_count(self) -> int:
        return len(self.rows)
    ####

    def exact_station(
        self,
        x_over_radius: float,
        *,
        tolerance: float = 1.0e-9,
    ) -> tuple[float, float, float]:
        """Return a recorded x/R row only; no axial interpolation is performed."""

        requested = _finite_real(x_over_radius, "x_over_radius")
        allowed = _finite_real(tolerance, "tolerance")
        if allowed < 0.0:
            raise ValueError("tolerance must be nonnegative")
        ####
        for row in self.rows:
            if abs(row[0] - requested) <= allowed:
                return (row[0], row[1], row[2])
            ####
        ####
        raise ValueError("requested Eggers axial station is not present in the measurements")
    ####
####


@dataclass(frozen=True, slots=True)
class EggersProfileStation:
    """One measured radial profile, retaining every dimensionless source column."""

    x_over_radius: float
    half_centerline_velocity_radius_over_radius: float
    columns: tuple[str, ...]
    rows: tuple[tuple[float, ...], ...]

    def __post_init__(self) -> None:
        x_over_radius = _finite_real(self.x_over_radius, "x_over_radius")
        half_radius = _finite_real(
            self.half_centerline_velocity_radius_over_radius,
            "half_centerline_velocity_radius_over_radius",
        )
        columns = tuple(self.columns)
        rows = tuple(tuple(_finite_real(value, "profile table value") for value in row) for row in self.rows)
        if x_over_radius < 0.0 or half_radius <= 0.0:
            raise ValueError("Eggers profile station coordinates are outside their domain")
        ####
        if columns != EGGERS_PROFILE_COLUMNS or not rows:
            raise ValueError("Eggers profile station has an unexpected schema or no rows")
        ####
        if any(len(row) != len(columns) or any(not isfinite(value) for value in row) for row in rows):
            raise ValueError("Eggers profile rows must contain finite values for every column")
        ####
        if any(row[0] < 0.0 for row in rows):
            raise ValueError("Eggers profile r/R values must be nonnegative")
        ####
        object.__setattr__(self, "x_over_radius", x_over_radius)
        object.__setattr__(
            self,
            "half_centerline_velocity_radius_over_radius",
            half_radius,
        )
        object.__setattr__(self, "columns", columns)
        object.__setattr__(self, "rows", rows)
    ####

    @property
    def radial_sample_count(self) -> int:
        return len(self.rows)
    ####
####


@dataclass(frozen=True, slots=True)
class EggersDataset:
    """Integrity-checked data with an explicit research-only claim ceiling."""

    case_id: str
    source_id: str
    source_record_url: str
    validation_archive_url: str
    subset_sha256: str
    reference_scales: tuple[tuple[str, float], ...]
    source_members: tuple[tuple[str, str], ...]
    axial: EggersAxialTable
    profiles: tuple[EggersProfileStation, ...]
    limitations: tuple[str, ...]

    def __post_init__(self) -> None:
        reference_scales = tuple((str(name), _finite_real(value, f"reference scale {name}")) for name, value in self.reference_scales)
        members = tuple((str(name), str(digest)) for name, digest in self.source_members)
        profiles = tuple(self.profiles)
        limitations = tuple(str(value) for value in self.limitations)
        if not self.case_id or not self.source_id or not self.subset_sha256:
            raise ValueError("Eggers dataset identity and digest are required")
        ####
        if not reference_scales or any(value <= 0.0 for _, value in reference_scales):
            raise ValueError("Eggers dataset requires positive reference scales")
        ####
        if len({name for name, _ in reference_scales}) != len(reference_scales):
            raise ValueError("Eggers reference scale names must be unique")
        ####
        if not members or not profiles or not limitations:
            raise ValueError("Eggers dataset requires members, profiles, and limitations")
        ####
        if any(not isinstance(profile, EggersProfileStation) for profile in profiles):
            raise TypeError("profiles must contain EggersProfileStation values")
        ####
        if any(second.x_over_radius <= first.x_over_radius for first, second in zip(profiles, profiles[1:])):
            raise ValueError("Eggers profile x/R stations must be strictly increasing")
        ####
        object.__setattr__(self, "reference_scales", reference_scales)
        object.__setattr__(self, "source_members", members)
        object.__setattr__(self, "profiles", profiles)
        object.__setattr__(self, "limitations", limitations)
    ####

    @property
    def source_profile_admitted(self) -> bool:
        return False
    ####

    @property
    def physical_validation_verified(self) -> bool:
        return False
    ####

    @property
    def production_claim_allowed(self) -> bool:
        return False
    ####

    def exact_profile_station(
        self,
        x_over_radius: float,
        *,
        tolerance: float = 1.0e-9,
    ) -> EggersProfileStation:
        """Return an exact recorded x/R profile; no station interpolation occurs."""

        requested = _finite_real(x_over_radius, "x_over_radius")
        allowed = _finite_real(tolerance, "tolerance")
        if allowed < 0.0:
            raise ValueError("tolerance must be nonnegative")
        ####
        for profile in self.profiles:
            if abs(profile.x_over_radius - requested) <= allowed:
                return profile
            ####
        ####
        raise ValueError("requested Eggers profile station is not present in the measurements")
    ####

    def as_report(self) -> dict[str, Any]:
        return {
            "schema_id": "nasa-eggers-measurement-intake@1",
            "case_id": self.case_id,
            "source_id": self.source_id,
            "source_record_url": self.source_record_url,
            "validation_archive_url": self.validation_archive_url,
            "subset_sha256": self.subset_sha256,
            "reference_scales": dict(self.reference_scales),
            "source_members": [{"archive_path": name, "sha256": digest} for name, digest in self.source_members],
            "axial_station_count": self.axial.station_count,
            "profile_station_count": len(self.profiles),
            "profile_radial_sample_counts": [profile.radial_sample_count for profile in self.profiles],
            "profile_x_over_radius": [profile.x_over_radius for profile in self.profiles],
            "axial_columns": list(self.axial.columns),
            "profile_columns": list(EGGERS_PROFILE_COLUMNS),
            "source_profile_admitted": self.source_profile_admitted,
            "matched_provider_comparison_created": False,
            "comparison_eligibility": {
                "schema_id": "nasa-eggers-comparison-eligibility@1",
                "status": "blocked_for_current_solver_lanes",
                "measured_space": [
                    "dimensionless axial centerline velocity and jet width at exact x/R stations",
                    "dimensionless local axial velocity and reported rho*u, rho*u*r, and rho*u^2*r profile quantities at exact x/R and r/R samples",
                ],
                "axisymmetric_rotational_moc": {
                    "eligible": False,
                    "blockers": [
                        "exit profile has no measured r/R=0 sample",
                        "exit profile does not provide radial velocity or flow angle",
                        "exit profile includes a subsonic outer region while the MOC startline requires every station to be supersonic",
                        "the current marcher is an open inviscid characteristic field without turbulent mixing or ambient/global closure",
                    ],
                },
                "integral_straight": {
                    "eligible": False,
                    "blockers": [
                        "the top-hat integral lane returns bulk conserved states rather than the measured radial velocity and density profiles",
                        "its pressure-matched handoff is not the Eggers measured initial condition",
                    ],
                },
                "quantitative_acceptance_blockers": [
                    "the staged measurement tables do not include pointwise experimental uncertainty",
                    "the staged case is one turbulent air-jet operating condition and does not establish cross-case held-out acceptance",
                ],
                "valid_next_path": "Use Eggers only with a separately specified axisymmetric turbulent-air-jet solver and measurement operator. Bind the measured operating condition, preserve the NASA reduction assumptions, compare published velocity and density-derived profile quantities in their native normalization at recorded coordinates, and establish uncertainty and independent held-out cases before acceptance.",
                "out_of_scope_products": ["Signature", "ray transfer", "focal-plane array", "rocket-plume validation"],
                "evidence": [
                    "https://www.grc.nasa.gov/WWW/wind/valid/axinoz/axinoz.html",
                    "https://ntrs.nasa.gov/api/citations/19730018486/downloads/19730018486.pdf",
                ],
            },
            "physical_validation_verified": self.physical_validation_verified,
            "production_claim_allowed": self.production_claim_allowed,
            "limitations": list(self.limitations),
        }
    ####
####


def parse_eggers_axial_ascii(text: str) -> EggersAxialTable:
    """Parse the exact NASA ``axial.dat`` columns without rescaling them."""

    lines = text.splitlines()
    if not lines or tuple(lines[0].split()) != EGGERS_AXIAL_COLUMNS:
        raise EggersDataError("Eggers axial table header does not match x U r5")
    ####
    rows = tuple(_parse_numeric_row(line, expected_count=len(EGGERS_AXIAL_COLUMNS), table="axial") for line in lines[1:] if line.strip())
    try:
        return EggersAxialTable(columns=EGGERS_AXIAL_COLUMNS, rows=rows)
    except ValueError as error:
        raise EggersDataError(str(error)) from error
    ####
####


def parse_eggers_profile_ascii(text: str) -> tuple[EggersProfileStation, ...]:
    """Parse all exact x/R and r5/R profile blocks from NASA ``profile.dat``."""

    profiles: list[EggersProfileStation] = []
    current_x: float | None = None
    current_r5: float | None = None
    has_columns = False
    rows: list[tuple[float, ...]] = []

    def finish_station() -> None:
        if current_x is None or current_r5 is None:
            return
        ####
        if not has_columns:
            raise EggersDataError("Eggers profile station is missing its column header")
        ####
        try:
            profiles.append(
                EggersProfileStation(
                    x_over_radius=current_x,
                    half_centerline_velocity_radius_over_radius=current_r5,
                    columns=EGGERS_PROFILE_COLUMNS,
                    rows=tuple(rows),
                )
            )
        except ValueError as error:
            raise EggersDataError(str(error)) from error
        ####
    ####

    for line in text.splitlines():
        station_match = _PROFILE_STATION.match(line)
        if station_match is not None:
            finish_station()
            current_x = _parse_finite_token(station_match.group(1), "profile x/R")
            current_r5 = _parse_finite_token(station_match.group(2), "profile r5/R")
            rows = []
            has_columns = False
            continue
        ####
        if current_x is None or not line.strip():
            continue
        ####
        columns = tuple(line.split())
        if not has_columns:
            if columns != EGGERS_PROFILE_COLUMNS:
                continue
            ####
            has_columns = True
            continue
        ####
        rows.append(
            _parse_numeric_row(
                line,
                expected_count=len(EGGERS_PROFILE_COLUMNS),
                table="profile",
            )
        )
    ####
    finish_station()
    if not profiles:
        raise EggersDataError("Eggers profile table contains no measured stations")
    ####
    if any(second.x_over_radius <= first.x_over_radius for first, second in zip(profiles, profiles[1:])):
        raise EggersDataError("Eggers profile x/R stations must be strictly increasing")
    ####
    return tuple(profiles)
####


def load_nasa_eggers_subset(
    subset_path: str | Path,
    manifest_path: str | Path,
) -> EggersDataset:
    """Verify the complete staged subset, then parse source-unit measurements."""

    subset_file = Path(subset_path)
    manifest_file = Path(manifest_path)
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        package_bytes = subset_file.read_bytes()
    except (OSError, json.JSONDecodeError) as error:
        raise EggersDataError(f"cannot read Eggers subset or manifest: {error}") from error
    ####
    if not isinstance(manifest, dict):
        raise EggersDataError("Eggers manifest must be a JSON object")
    ####
    if manifest.get("schema_id") != "nasa-eggers-axisymmetric-validation-candidate@1":
        raise EggersDataError("Eggers manifest schema is unsupported")
    ####
    package_digest = hashlib.sha256(package_bytes).hexdigest()
    if package_digest != manifest.get("subset_sha256"):
        raise EggersDataError("Eggers subset digest does not match its manifest")
    ####
    if len(package_bytes) != manifest.get("subset_size_bytes"):
        raise EggersDataError("Eggers subset size does not match its manifest")
    ####
    for flag in (
        "source_profile_admitted",
        "physical_validation_verified",
        "production_claim_allowed",
    ):
        if manifest.get(flag) is not False:
            raise EggersDataError(f"Eggers manifest must keep {flag}=false")
        ####
    ####

    records = manifest.get("source_members")
    if not isinstance(records, list) or not records:
        raise EggersDataError("Eggers manifest must list source members")
    ####
    expected_members: dict[str, tuple[str, int]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise EggersDataError("Eggers source member records must be objects")
        ####
        member = record.get("archive_path")
        digest = record.get("sha256")
        size = record.get("size_bytes")
        if not isinstance(member, str) or not isinstance(digest, str) or isinstance(size, bool) or not isinstance(size, int) or size < 0 or member in expected_members:
            raise EggersDataError("Eggers source member metadata is invalid")
        ####
        expected_members[member] = (digest, size)
    ####
    if set(expected_members) != {_EGGERS_AXIAL_MEMBER, _EGGERS_PROFILE_MEMBER}:
        raise EggersDataError("Eggers manifest must identify axial.dat and profile.dat")
    ####

    try:
        with ZipFile(subset_file) as archive:
            if archive.testzip() is not None:
                raise EggersDataError("Eggers ZIP member failed its CRC check")
            ####
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise EggersDataError("Eggers ZIP contains duplicate member names")
            ####
            checksum_map = _parse_checksums(archive.read("checksums.sha256"))
            try:
                provenance = json.loads(archive.read("provenance.json").decode("utf-8"))
            except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as error:
                raise EggersDataError("Eggers provenance record is invalid") from error
            ####
            if not isinstance(provenance, dict):
                raise EggersDataError("Eggers provenance record must be a JSON object")
            ####
            if provenance.get("source_id") != manifest.get("source_id"):
                raise EggersDataError("Eggers provenance source ID disagrees with manifest")
            ####
            if any(
                provenance.get(flag) is not False
                for flag in (
                    "source_profile_admitted",
                    "physical_validation_verified",
                    "production_claim_allowed",
                )
            ):
                raise EggersDataError("Eggers provenance must keep promotion flags false")
            ####
            provenance_members = provenance.get("source_members")
            if not isinstance(provenance_members, list):
                raise EggersDataError("Eggers provenance must list source members")
            ####
            provenance_member_map = {record.get("archive_path"): record for record in provenance_members if isinstance(record, dict)}
            if set(provenance_member_map) != set(expected_members):
                raise EggersDataError("Eggers provenance members disagree with manifest")
            ####
            for member, (expected_digest, expected_size) in expected_members.items():
                provenance_record = provenance_member_map[member]
                if provenance_record.get("sha256") != expected_digest or provenance_record.get("size_bytes") != expected_size:
                    raise EggersDataError("Eggers provenance digests disagree with manifest")
                ####
            ####
            provenance_scales = provenance.get("reference_scales")
            manifest_scales = manifest.get("reference_scales")
            if not isinstance(provenance_scales, dict) or not isinstance(manifest_scales, dict):
                raise EggersDataError("Eggers reference scales are required")
            ####
            if provenance_scales != manifest_scales:
                raise EggersDataError("Eggers reference scales disagree with manifest")
            ####
            if not provenance_scales or any(_finite_real(value, f"reference scale {name}") <= 0.0 for name, value in provenance_scales.items()):
                raise EggersDataError("Eggers reference scales must be positive")
            ####
            if set(checksum_map) != set(expected_members):
                raise EggersDataError("Eggers package checksum list has unexpected members")
            ####
            source_bytes: dict[str, bytes] = {}
            for member, (expected_digest, expected_size) in expected_members.items():
                payload = archive.read(member)
                actual_digest = hashlib.sha256(payload).hexdigest()
                if len(payload) != expected_size or actual_digest != expected_digest:
                    raise EggersDataError(f"Eggers source member failed integrity check: {member}")
                ####
                if checksum_map[member] != expected_digest:
                    raise EggersDataError(f"Eggers checksum list disagrees for {member}")
                ####
                source_bytes[member] = payload
            ####
        ####
    except (BadZipFile, KeyError, OSError) as error:
        raise EggersDataError(f"cannot read Eggers ZIP subset: {error}") from error
    ####

    try:
        axial_text = source_bytes[_EGGERS_AXIAL_MEMBER].decode("ascii")
        profile_text = source_bytes[_EGGERS_PROFILE_MEMBER].decode("ascii")
    except UnicodeDecodeError as error:
        raise EggersDataError("Eggers source tables must be ASCII") from error
    ####
    axial = parse_eggers_axial_ascii(axial_text)
    profiles = parse_eggers_profile_ascii(profile_text)
    if axial.station_count != manifest.get("axial_centerline_station_count"):
        raise EggersDataError("Eggers axial station count does not match the manifest")
    ####
    if len(profiles) != manifest.get("profile_station_count"):
        raise EggersDataError("Eggers profile station count does not match the manifest")
    ####
    if axial.rows[0][0] != 0.0 or profiles[0].x_over_radius != 0.0:
        raise EggersDataError("Eggers tables must retain their measured x/R=0 station")
    ####

    member_sources = {record["archive_path"]: record.get("source_url", "") for record in records}
    if any(not member_sources.get(member) for member in expected_members):
        raise EggersDataError("Eggers source member URLs are required")
    ####
    limitations = manifest.get("limitations")
    if not isinstance(limitations, list) or not limitations or any(not isinstance(item, str) or not item for item in limitations):
        raise EggersDataError("Eggers manifest limitations must be nonempty text")
    ####
    return EggersDataset(
        case_id=str(manifest.get("case_id", "")),
        source_id=str(manifest.get("source_id", "")),
        source_record_url=str(manifest.get("source_record_url", "")),
        validation_archive_url=str(manifest.get("validation_archive_url", "")),
        subset_sha256=package_digest,
        reference_scales=tuple((name, float(value)) for name, value in sorted(provenance_scales.items())),
        source_members=tuple((member, expected_members[member][0]) for member in sorted(expected_members)),
        axial=axial,
        profiles=profiles,
        limitations=tuple(limitations),
    )
####


def _parse_checksums(payload: bytes) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as error:
        raise EggersDataError("Eggers checksum list must be ASCII") from error
    ####
    checksums: dict[str, str] = {}
    for line in lines:
        parts = line.split("  ", 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]) or not parts[1] or parts[1] in checksums:
            raise EggersDataError("Eggers checksum list contains a malformed entry")
        ####
        checksums[parts[1]] = parts[0]
    ####
    return checksums
####


def _parse_numeric_row(
    line: str,
    *,
    expected_count: int,
    table: str,
) -> tuple[float, ...]:
    try:
        values = tuple(float(token) for token in line.split())
    except ValueError as error:
        raise EggersDataError(f"Eggers {table} table contains a nonnumeric row") from error
    ####
    if len(values) != expected_count or any(not isfinite(value) for value in values):
        raise EggersDataError(f"Eggers {table} row has invalid width or nonfinite values")
    ####
    return values
####


def _finite_real(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    ####
    numeric = float(value)
    if not isfinite(numeric):
        raise ValueError(f"{name} must be a finite real number")
    ####
    return numeric
####


def _parse_finite_token(value: str, name: str) -> float:
    try:
        numeric = float(value)
    except ValueError as error:
        raise EggersDataError(f"{name} must be a finite numeric value") from error
    ####
    if not isfinite(numeric):
        raise EggersDataError(f"{name} must be a finite numeric value")
    ####
    return numeric
####
