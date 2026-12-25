from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

import pytest

from exhaust_plume.validation.nasa_eggers import (
    EggersDataError,
    load_nasa_eggers_subset,
    parse_eggers_axial_ascii,
    parse_eggers_profile_ascii,
)


def _paths(repository: Path) -> tuple[Path, Path]:
    manifest_path = repository / "docs/validation/nasa_eggers_mach222_validation_candidate_v1.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    subset_path = repository / "docs/validation" / manifest["subset_path"]
    return subset_path, manifest_path
####


def test_nasa_eggers_subset_hashes_and_exit_profile_scope() -> None:
    repository = Path(__file__).parents[3]
    subset_path, manifest_path = _paths(repository)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    subset = subset_path.read_bytes()

    assert hashlib.sha256(subset).hexdigest() == manifest["subset_sha256"]
    assert len(subset) == manifest["subset_size_bytes"]
    assert manifest["comparison_status"] == "blocked: current solver lanes cannot produce the measured profile; pointwise uncertainty is unavailable"
    assert manifest["source_profile_admitted"] is False
    assert manifest["physical_validation_verified"] is False
    assert manifest["production_claim_allowed"] is False

    with ZipFile(subset_path) as archive:
        assert archive.testzip() is None
        packaged_checksums = {member: digest for digest, member in (line.split("  ", 1) for line in archive.read("checksums.sha256").decode("ascii").splitlines())}
        source_members = {record["archive_path"]: record for record in manifest["source_members"]}
        assert set(packaged_checksums) == set(source_members)
        for member, record in source_members.items():
            payload = archive.read(member)
            assert len(payload) == record["size_bytes"]
            assert hashlib.sha256(payload).hexdigest() == record["sha256"]
            assert packaged_checksums[member] == record["sha256"]
        ####

        axial_lines = archive.read("source_members/axial.dat").decode("ascii").splitlines()
        axial_rows = [line.split() for line in axial_lines[1:] if line.strip()]
        assert len(axial_rows) == 30
        assert float(axial_rows[0][0]) == 0.0

        profile_lines = archive.read("source_members/profile.dat").decode("ascii").splitlines()
        station_headers = [(index, float(match.group(1))) for index, line in enumerate(profile_lines) if (match := re.match(r"\s*x\s*=\s*([-+0-9.]+)", line)) is not None]
        assert len(station_headers) == 30
        assert station_headers[0][1] == 0.0
        assert manifest["profile_station_count"] == len(station_headers)

        exit_start = station_headers[0][0]
        exit_end = station_headers[1][0]
        exit_rows = []
        for line in profile_lines[exit_start + 1 : exit_end]:
            try:
                row = tuple(float(value) for value in line.split())
            except ValueError:
                continue
            ####
            if len(row) == 6:
                exit_rows.append(row)
            ####
        ####
        assert len(exit_rows) == 29
        assert exit_rows[0][0] == 0.0662
        assert exit_rows[-1][0] == 1.0
        assert min(row[1] for row in exit_rows) == 0.0
    ####
####


def test_nasa_eggers_loader_preserves_exact_tables_and_nonpromotion_flags() -> None:
    repository = Path(__file__).parents[3]
    subset_path, manifest_path = _paths(repository)
    dataset = load_nasa_eggers_subset(subset_path, manifest_path)

    assert dataset.axial.station_count == 30
    assert len(dataset.profiles) == 30
    assert dataset.axial.columns == ("x", "U", "r5")
    assert dataset.profiles[0].columns == ("r", "u", "u/U", "rho*u", "rho*u*r", "rho*u^2*r")
    assert dataset.profiles[0].rows[0][0] == 0.0662
    assert dataset.profiles[0].rows[-1][0] == 1.0
    nonmonotonic_station = dataset.exact_profile_station(11.03)
    assert nonmonotonic_station.rows[2][0] == 0.6091
    assert nonmonotonic_station.rows[3][0] == 0.566
    assert dataset.axial.exact_station(0.0) == (0.0, 1.0, 0.9964)
    assert dataset.exact_profile_station(0.0) is dataset.profiles[0]
    assert dict(dataset.reference_scales)["nozzle_exit_radius_in"] == 0.5035
    assert dict(dataset.reference_scales)["nozzle_exit_velocity_ft_per_s"] == 1765.0
    assert dataset.source_profile_admitted is False
    assert dataset.physical_validation_verified is False
    assert dataset.production_claim_allowed is False
    assert dataset.as_report()["matched_provider_comparison_created"] is False
    assert dataset.as_report()["comparison_eligibility"]["status"] == "blocked_for_current_solver_lanes"

    with pytest.raises(ValueError, match="not present"):
        dataset.exact_profile_station(0.1)
    ####
    with pytest.raises(ValueError, match="finite real"):
        dataset.axial.exact_station(True)
    ####
    with pytest.raises(ValueError, match="finite real"):
        dataset.exact_profile_station("0.0")
    ####
####


def test_nasa_eggers_loader_rejects_promotion_flag_in_manifest(tmp_path: Path) -> None:
    repository = Path(__file__).parents[3]
    subset_path, manifest_path = _paths(repository)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["production_claim_allowed"] = True
    tampered_manifest = tmp_path / "manifest.json"
    tampered_manifest.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(EggersDataError, match="production_claim_allowed=false"):
        load_nasa_eggers_subset(subset_path, tampered_manifest)
    ####
####


def test_nasa_eggers_loader_rejects_tampered_package_digest(tmp_path: Path) -> None:
    repository = Path(__file__).parents[3]
    subset_path, manifest_path = _paths(repository)
    tampered_bytes = bytearray(subset_path.read_bytes())
    tampered_bytes[-1] ^= 1
    tampered_subset = tmp_path / "tampered.zip"
    tampered_subset.write_bytes(tampered_bytes)

    with pytest.raises(EggersDataError, match="subset digest"):
        load_nasa_eggers_subset(tampered_subset, manifest_path)
    ####
####


def test_nasa_eggers_ascii_parsers_reject_malformed_rows() -> None:
    with pytest.raises(EggersDataError, match="invalid width"):
        parse_eggers_axial_ascii("x U r5\n0.0 1.0\n")
    ####

    malformed_profile = "x = 0.00 r5 = 0.9964\nr u u/U rho*u rho*u*r rho*u^2*r\n0.1 1.0 1.0 1.0 0.1\n"
    with pytest.raises(EggersDataError, match="invalid width"):
        parse_eggers_profile_ascii(malformed_profile)
    ####
####
