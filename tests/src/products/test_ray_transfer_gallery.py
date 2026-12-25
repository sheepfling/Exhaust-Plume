from __future__ import annotations

import csv
import hashlib
import json

import pytest

from exhaust_plume.api.v1 import SampleStatus, SampleStatusCode
from exhaust_plume.contracts.ray_transfer_v1 import (
    SpectralRayTransferResult as ProviderSpectralRayTransferResult,
)
from exhaust_plume.products import (
    MISSION_RAY_TRANSFER_GALLERY_SCHEMA,
    MissionRayTransferEvaluator,
    MissionRayTransferGalleryManifest,
    render_mission_ray_transfer_gallery,
)
from src.products.test_mission_timeline import (
    _ray_transfer_for_state,
    _timeline,
)


def _evaluated_timeline(*, fail_first_ray_at_zero: bool = False):
    def ray_transfer_at(state):
        request, result = _ray_transfer_for_state(state)
        if not fail_first_ray_at_zero or state.time_s != 0.0:
            return request, result
        ####

        payload = result.model_dump(mode="python")
        wavelength_count = len(request.wavelengths_m)
        payload["source_spectral_radiance"] = [
            list(row) for row in payload["source_spectral_radiance"]
        ]
        payload["background_transmittance"] = [
            list(row) for row in payload["background_transmittance"]
        ]
        payload["validity_mask"] = [list(row) for row in payload["validity_mask"]]
        payload["ray_status"] = list(payload["ray_status"])
        payload["hit_mask"] = list(payload["hit_mask"])
        payload["source_spectral_radiance"][0] = [0.0] * wavelength_count
        payload["background_transmittance"][0] = [1.0] * wavelength_count
        payload["validity_mask"][0] = [False] * wavelength_count
        payload["ray_status"][0] = SampleStatus(
            code=SampleStatusCode.BACKEND_FAILURE,
            message="synthetic failed-ray fixture",
        )
        payload["hit_mask"][0] = False
        if payload["optical_depth"] is not None:
            payload["optical_depth"] = [
                list(row) for row in payload["optical_depth"]
            ]
            payload["optical_depth"][0] = [0.0] * wavelength_count
        ####
        if payload["plume_intersection_t_m"] is not None:
            payload["plume_intersection_t_m"] = list(
                payload["plume_intersection_t_m"]
            )
            payload["plume_intersection_t_m"][0] = None
        ####
        return request, ProviderSpectralRayTransferResult.model_validate(payload)
    ####

    return MissionRayTransferEvaluator(
        timeline=_timeline(),
        ray_transfer_at=ray_transfer_at,
    ).evaluate_timeline((0.0, 5.0, 10.0))
####


def test_mission_ray_transfer_gallery_writes_exact_lineage_and_hashed_views(
    tmp_path,
) -> None:
    timeline = _evaluated_timeline()
    output = tmp_path / "ray-gallery"

    manifest = render_mission_ray_transfer_gallery(
        timeline,
        output,
        wavelength_index=1,
        ray_indices=(1, 0),
    )

    assert isinstance(manifest, MissionRayTransferGalleryManifest)
    assert manifest.schema == MISSION_RAY_TRANSFER_GALLERY_SCHEMA
    assert manifest.times_s == (0.0, 5.0, 10.0)
    assert manifest.wavelengths_m == (1.0e-6, 2.0e-6, 3.0e-6)
    assert manifest.selected_wavelength_index == 1
    assert manifest.selected_ray_indices == (1, 0)
    assert manifest.source_position_frame_id == "world"
    assert manifest.ray_frame_id == "sensor"
    assert len(manifest.artifacts) == 12

    for artifact in manifest.artifacts:
        path = output / artifact.path
        assert path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == artifact.sha256
    ####

    serialized_manifest = json.loads(manifest.manifest_path.read_text(encoding="utf-8"))
    assert serialized_manifest["request_digests_sha256"] == list(
        manifest.request_digests_sha256
    )
    source_payload = json.loads(
        (output / "mission_ray_transfer_source.json").read_text(encoding="utf-8")
    )
    assert [sample["state"]["time_s"] for sample in source_payload["samples"]] == [
        0.0,
        5.0,
        10.0,
    ]
    assert [
        sample["result"]["metadata"]["request_digest_sha256"]
        for sample in source_payload["samples"]
    ] == list(manifest.request_digests_sha256)

    index_html = (output / "index.html").read_text(encoding="utf-8")
    assert "no frame transform is inferred" in index_html
    assert "Exact mission samples only" in index_html
    assert "offline gallery uses local files only" in index_html
    assert "diagnostic" in index_html
    assert "https://" not in index_html
    assert "fetch(" not in index_html

    with (output / "ray_transfer_samples.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    ####
    assert len(rows) == 3 * 2 * 3
    selected = next(
        row
        for row in rows
        if row["time_s"] == "5.0"
        and row["ray_index"] == "1"
        and row["wavelength_index"] == "2"
    )
    assert selected["valid"] == "True"
    assert selected["source_spectral_radiance_W_m2_sr_m"]
####


def test_mission_ray_transfer_gallery_keeps_invalid_samples_masked(tmp_path) -> None:
    timeline = _evaluated_timeline(fail_first_ray_at_zero=True)

    render_mission_ray_transfer_gallery(timeline, tmp_path)

    with (tmp_path / "ray_transfer_samples.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    ####
    failed = next(
        row
        for row in rows
        if row["time_s"] == "0.0"
        and row["ray_index"] == "0"
        and row["wavelength_index"] == "0"
    )
    assert failed["valid"] == "False"
    assert failed["status"] == "backend_failure"
    assert failed["source_spectral_radiance_W_m2_sr_m"] == ""
    assert failed["background_transmittance"] == ""
    assert failed["optical_depth"] == ""
####


@pytest.mark.parametrize(
    ("wavelength_index", "ray_indices", "error_type"),
    (
        (True, None, TypeError),
        (99, None, ValueError),
        (0, (True,), ValueError),
        (0, (0, 0), ValueError),
        (0, (), ValueError),
        (0, "0", TypeError),
    ),
)
def test_mission_ray_transfer_gallery_rejects_invalid_selectors(
    tmp_path,
    wavelength_index,
    ray_indices,
    error_type,
) -> None:
    with pytest.raises(error_type):
        render_mission_ray_transfer_gallery(
            _evaluated_timeline(),
            tmp_path / "invalid",
            wavelength_index=wavelength_index,
            ray_indices=ray_indices,
        )
    ####
####
