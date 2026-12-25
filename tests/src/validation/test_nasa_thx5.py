from __future__ import annotations

import json
from pathlib import Path

import pytest

from exhaust_plume.validation.nasa_thx5 import (
    NASA_THX5_PIV_NEAREST_PLANE_OPERATOR_ID,
    NASA_THX5_RAMAN_EXACT_STATION_OPERATOR_ID,
    Thx5DataError,
    load_nasa_thx5_subset,
    parse_thx5_piv_ascii,
    parse_thx5_raman_ascii,
)


def test_piv_parser_preserves_values_and_nearest_plane_location() -> None:
    payload = b'TITLE="small" VARIABLES = "X mm", "Y mm", "U m/s" ZONE T="small", j=2,i=2,F=POINT\n50.7 -1.0 10.0\n50.7 1.0 11.0\n51.5 -1.0 12.0\n51.5 1.0 13.0\n'
    field = parse_thx5_piv_ascii(
        payload,
        source_member="small.dat",
        source_sha256="a" * 64,
    )

    plane = field.nearest_plane(1.0)

    assert field.row_count == 4
    assert plane.operator_id == NASA_THX5_PIV_NEAREST_PLANE_OPERATOR_ID
    assert plane.measured_x_over_d == pytest.approx(50.7 / 50.8)
    assert plane.coordinate_offset_over_d == pytest.approx(50.7 / 50.8 - 1.0)
    assert plane.row_count == 2
    assert plane.column("U m/s").tolist() == [10.0, 11.0]
    with pytest.raises(ValueError, match="outside measured"):
        field.nearest_plane(0.5)
    ####
    with pytest.raises(TypeError, match="must not be a boolean"):
        field.nearest_plane(True)
    ####
    with pytest.raises(KeyError):
        plane.column("not a source column")
    ####
####


def test_piv_parser_rejects_declared_grid_size_mismatch() -> None:
    payload = b'TITLE="small" VARIABLES = "X mm", "Y mm", "U m/s" ZONE T="small", j=2,i=2,F=POINT\n50.7 -1.0 10.0\n'

    with pytest.raises(Thx5DataError, match="header declares"):
        parse_thx5_piv_ascii(payload, source_member="small.dat", source_sha256="a" * 64)
    ####
####


def test_raman_parser_exposes_only_exact_radial_station_samples() -> None:
    payload = (
        b'Title = "small", Variables = "x/D", "z/D", "Mean Density[kg/m^3]", '
        b'"Rho Std Dev [kg/m^3]", "RHOnoz [kg/m^3]", "RHOamb [kg/m^3]", '
        b'"RHOsl [kg/m^3]"\n'
        b'ZONE T="x/D=1"\n'
        b"1.0000 0.0000 1.1544 0.0162 1.1628 1.2353 1.0524\n"
        b"1.0000 0.3000 1.1655 0.0157 1.1628 1.2353 1.0524\n"
        b'ZONE T="x/D=2"\n'
        b"2.0000 0.0000 1.1400 0.0160 1.1628 1.2353 1.0524\n"
        b"2.0000 0.3000 1.1500 0.0170 1.1628 1.2353 1.0524\n"
    )
    profiles = parse_thx5_raman_ascii(
        payload,
        source_member="density.dat",
        source_sha256="b" * 64,
    )

    station = profiles.exact_station(1.0)

    assert profiles.measurement_name == "density"
    assert profiles.units == "kg/m^3"
    assert profiles.operator_id == NASA_THX5_RAMAN_EXACT_STATION_OPERATOR_ID
    assert station.points[0].mean_value == pytest.approx(1.1544)
    assert station.points[0].standard_deviation == pytest.approx(0.0162)
    with pytest.raises(ValueError, match="not present"):
        profiles.exact_station(1.5)
    ####
    with pytest.raises(TypeError, match="must not be a boolean"):
        profiles.exact_station(1.0, tolerance=True)
    ####
####


def test_raman_parser_rejects_rows_assigned_to_the_wrong_zone() -> None:
    payload = b'Title = "small", Variables = "x/D", "z/D", "Mean Temperature[K]", "Std Dev [K]", "Tnoz [K]", "Tamb [K]", "Tsl [K]"\nZONE T="x/D=1"\n2.0000 0.0000 293.1 2.7 292.7 280.3 348.4\n'

    with pytest.raises(Thx5DataError, match="does not match its zone"):
        parse_thx5_raman_ascii(payload, source_member="temperature.dat", source_sha256="c" * 64)
    ####
####


def test_nasa_thx5_subset_loads_with_source_hashes_and_nonpromotion_flags() -> None:
    repository = Path(__file__).parents[3]
    dataset = load_nasa_thx5_subset(
        repository / "docs/validation/supplements/nasa_thx5_smc020_2001_v1.zip",
        repository / "docs/validation/nasa_thx5_mach2_2001_validation_v1.json",
    )

    assert dataset.case_id == "SMC020-2001"
    assert dataset.source_id == "nasa_thx5_supersonic_jets_2020"
    assert dataset.piv.row_count == 236_924
    assert len(dataset.piv.source_sha256) == 64
    assert dataset.density.measurement_name == "density"
    assert dataset.temperature.measurement_name == "temperature"
    assert tuple(station.x_over_d for station in dataset.density.stations) == (
        1.0,
        2.0,
        4.0,
        6.0,
        8.0,
        10.0,
        12.0,
        16.0,
        20.0,
    )
    plane = dataset.piv.nearest_plane(1.0)
    assert plane.measured_x_over_d == pytest.approx(1.0061437007874017)
    assert plane.row_count == 244
    assert dataset.physical_validation_verified is False
    assert dataset.production_claim_allowed is False
    report = dataset.as_report()
    assert report["matched_provider_comparison_created"] is False
    assert report["source_profile_admitted"] is False
    assert report["physical_validation_verified"] is False
    assert report["production_claim_allowed"] is False
####


def test_nasa_thx5_loader_rejects_a_changed_subset_digest(tmp_path: Path) -> None:
    repository = Path(__file__).parents[3]
    subset_path = repository / "docs/validation/supplements/nasa_thx5_smc020_2001_v1.zip"
    manifest_path = repository / "docs/validation/nasa_thx5_mach2_2001_validation_v1.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["subset_sha256"] = "0" * 64
    changed_manifest = tmp_path / "changed-manifest.json"
    changed_manifest.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(Thx5DataError, match="subset SHA-256"):
        load_nasa_thx5_subset(subset_path, changed_manifest)
    ####
####
