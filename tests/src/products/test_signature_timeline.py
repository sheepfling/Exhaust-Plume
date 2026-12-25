from __future__ import annotations

import csv
import json

import pytest

from exhaust_plume.api.v1 import (
    SampleStatus,
    SampleStatusCode,
    SpectralSignatureRequest,
    SpectralSignatureResult,
    TimeModel,
)
from exhaust_plume.products import (
    SignatureAngularBinning,
    SignatureTimeline,
    SignatureTimelineQuery,
    SignatureTimelineSample,
    SignatureTimelineSelectionError,
    SIGNATURE_TIMELINE_INTERACTIVE_SCHEMA,
    build_signature_angular_heatmap,
    build_signature_direction_series,
    direction_to_azimuth_elevation,
    evaluate_signature_table_asset,
    render_signature_timeline_gallery,
    write_interactive_signature_timeline_gallery,
)
from exhaust_plume.providers.signature_table import (
    SignatureTableConfiguration,
    SignatureTableDefinition,
)


def _request() -> SpectralSignatureRequest:
    return SpectralSignatureRequest(
        direction_frame_id="source-local",
        operating_point_id="showcase",
        source_to_observer_directions=(
            (-1.0, 0.0, 0.0),
            (0.0, -1.0, 0.0),
            (1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0),
        ),
        wavelengths_m=(1.0e-6, 2.0e-6),
    )
####


def _definition() -> SignatureTableDefinition:
    return SignatureTableDefinition(
        frame_id="source-local",
        wavelengths_m=(1.0e-6, 2.0e-6),
        direction_cosine_nodes=(-1.0, 0.0, 1.0),
        spectral_radiant_intensity_w_sr_m=((1.0, 2.0), (3.0, 4.0), (5.0, 6.0)),
        spectral_radiant_intensity_w_sr_m_by_time=(
            ((1.0, 2.0), (3.0, 4.0), (5.0, 6.0)),
            ((2.0, 4.0), (6.0, 8.0), (10.0, 12.0)),
        ),
        time_nodes_s=(0.0, 2.0),
        asset_id="signature-timeline-test",
        operating_point_id="showcase",
    )
####


def _timeline(times_s: tuple[float, ...] = (0.0, 2.0)) -> SignatureTimeline:
    definition = _definition()
    request = _request()
    configuration = SignatureTableConfiguration(time_model=TimeModel.PRESCRIBED_TRANSIENT)
    return SignatureTimeline(
        samples=tuple(
            SignatureTimelineSample(
                request=request,
                result=evaluate_signature_table_asset(
                    definition,
                    request,
                    configuration=configuration,
                    time_s=time_s,
                ),
            )
            for time_s in times_s
        )
    )
####


def test_direction_projection_uses_declared_azimuth_elevation_convention() -> None:
    east = direction_to_azimuth_elevation((1.0, 0.0, 0.0))
    north = direction_to_azimuth_elevation((0.0, 1.0, 0.0))
    zenith = direction_to_azimuth_elevation((0.0, 0.0, 1.0))

    assert east.azimuth_deg == pytest.approx(0.0)
    assert north.azimuth_deg == pytest.approx(90.0)
    assert zenith.azimuth_deg == pytest.approx(0.0)
    assert zenith.elevation_deg == pytest.approx(90.0)
####


@pytest.mark.parametrize('direction', ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0)))
def test_direction_projection_requires_a_unit_vector(direction: tuple[float, float, float]) -> None:
    with pytest.raises(ValueError, match='unit length'):
        direction_to_azimuth_elevation(direction)
    ####
####


def test_angular_heatmap_keeps_exact_time_samples_and_missing_bins() -> None:
    timeline = _timeline()
    heatmap = build_signature_angular_heatmap(
        timeline,
        time_s=2.0,
        wavelength_index=1,
        binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
    )

    assert heatmap.direction_frame_id == "source-local"
    assert heatmap.wavelength_m == pytest.approx(2.0e-6)
    assert heatmap.valid_direction_count == 5
    assert heatmap.invalid_direction_count == 0
    assert heatmap.cell_at(2, 1).mean_spectral_radiant_intensity_w_sr_m == pytest.approx(10.0)
    assert heatmap.cell_at(0, 0).mean_spectral_radiant_intensity_w_sr_m is None
    with pytest.raises(SignatureTimelineSelectionError, match="exact signature timeline sample"):
        build_signature_angular_heatmap(timeline, time_s=1.0, wavelength_index=0)
    ####
####


def test_direction_series_and_source_trajectory_retain_source_result_lineage() -> None:
    timeline = _timeline()
    series = build_signature_direction_series(timeline, direction_index=2, wavelength_index=0)
    trajectory = timeline.source_trajectory()

    assert series.direction == (1.0, 0.0, 0.0)
    assert series.times_s == (0.0, 2.0)
    assert series.spectral_radiant_intensity_w_sr_m == pytest.approx((5.0, 10.0))
    assert series.validity_mask == (True, True)
    assert len(series.result_ids) == 2
    assert trajectory.frame_id == "world"
    assert trajectory.positions_m == ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
####


def test_point_query_returns_exact_value_and_source_lineage() -> None:
    timeline = _timeline()

    query = timeline.query_at(time_s=2.0, direction_index=2, wavelength_index=1)

    assert isinstance(query, SignatureTimelineQuery)
    assert query.source_result_id == timeline.samples[1].result.metadata.result_id
    assert query.time_s == pytest.approx(2.0)
    assert query.position_frame_id == "world"
    assert query.position_m == (0.0, 0.0, 0.0)
    assert query.direction_frame_id == "source-local"
    assert query.direction_index == 2
    assert query.direction == (1.0, 0.0, 0.0)
    assert query.angular_coordinates.azimuth_deg == pytest.approx(0.0)
    assert query.wavelength_index == 1
    assert query.wavelength_m == pytest.approx(2.0e-6)
    assert query.spectral_radiant_intensity_w_sr_m == pytest.approx(12.0)
    assert query.valid is True
    assert query.status.code is SampleStatusCode.OK
####


def test_point_query_masks_invalid_wire_placeholders_and_rejects_nonexact_time() -> None:
    timeline = _timeline()
    payload = timeline.samples[1].result.model_dump(mode="python")
    payload["spectral_radiant_intensity"] = (
        (2.0, 4.0),
        (6.0, 8.0),
        (0.0, 0.0),
        (6.0, 8.0),
        (6.0, 8.0),
    )
    payload["validity_mask"] = (
        (True, True),
        (True, True),
        (False, False),
        (True, True),
        (True, True),
    )
    payload["direction_status"] = (
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
    )
    invalid_result = SpectralSignatureResult.model_validate(payload)
    invalid_timeline = SignatureTimeline(
        (timeline.samples[0], SignatureTimelineSample(timeline.samples[1].request, invalid_result))
    )

    query = invalid_timeline.query_at(time_s=2.0, direction_index=2, wavelength_index=1)

    assert query.valid is False
    assert query.spectral_radiant_intensity_w_sr_m is None
    assert query.absolute_standard_uncertainty_w_sr_m is None
    assert query.status.code is SampleStatusCode.OUTSIDE_APPLICABILITY
    with pytest.raises(SignatureTimelineSelectionError, match="exact signature timeline sample"):
        invalid_timeline.query_at(time_s=1.0, direction_index=2, wavelength_index=1)
    ####
####


def test_timeline_rejects_result_paired_with_same_shape_different_spectral_axes() -> None:
    timeline = _timeline()
    mismatched_request = timeline.samples[0].request.model_copy(
        update={"wavelengths_m": (1.1e-6, 2.0e-6)}
    )

    with pytest.raises(ValueError, match="request digest must exactly match the supplied request"):
        SignatureTimelineSample(mismatched_request, timeline.samples[0].result)
    ####
####


def test_heatmap_keeps_invalid_direction_samples_out_of_display_aggregate() -> None:
    timeline = _timeline()
    payload = timeline.samples[1].result.model_dump(mode="python")
    payload["spectral_radiant_intensity"] = (
        (2.0, 4.0),
        (6.0, 8.0),
        (0.0, 0.0),
        (6.0, 8.0),
        (6.0, 8.0),
    )
    payload["validity_mask"] = (
        (True, True),
        (True, True),
        (False, False),
        (True, True),
        (True, True),
    )
    payload["direction_status"] = (
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
    )
    invalid_result = SpectralSignatureResult.model_validate(payload)
    invalid_timeline = SignatureTimeline(
        (timeline.samples[0], SignatureTimelineSample(timeline.samples[1].request, invalid_result))
    )

    heatmap = build_signature_angular_heatmap(
        invalid_timeline,
        time_s=2.0,
        wavelength_index=1,
        binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
    )

    selected_cell = heatmap.cell_at(2, 1)
    assert heatmap.valid_direction_count == 4
    assert heatmap.invalid_direction_count == 1
    assert selected_cell.valid_direction_indices == (4,)
    assert selected_cell.invalid_direction_indices == (2,)
    assert selected_cell.mean_spectral_radiant_intensity_w_sr_m == pytest.approx(8.0)
####


def test_heatmap_mean_remains_finite_for_large_valid_samples() -> None:
    timeline = _timeline()
    payload = timeline.samples[0].result.model_dump(mode='python')
    payload['spectral_radiant_intensity'] = ((1.0e308, 1.0e308),) * 5
    payload['absolute_standard_uncertainty'] = ((1.0e308, 1.0e308),) * 5
    result = SpectralSignatureResult.model_validate(payload)
    large = SignatureTimeline((SignatureTimelineSample(timeline.samples[0].request, result),))
    heatmap = build_signature_angular_heatmap(
        large, time_s=0.0, wavelength_index=0,
        binning=SignatureAngularBinning(azimuth_bin_count=1, elevation_bin_count=1),
    )
    cell = heatmap.cell_at(0, 0)
    assert cell.mean_spectral_radiant_intensity_w_sr_m == 1.0e308
    assert cell.mean_absolute_standard_uncertainty_w_sr_m == 1.0e308
####


def test_timeline_rejects_changed_direction_or_wavelength_axes() -> None:
    timeline = _timeline()
    changed_request = _request().model_copy(update={"wavelengths_m": (1.1e-6, 2.0e-6)})
    changed_result = evaluate_signature_table_asset(
        _definition(),
        changed_request,
        configuration=SignatureTableConfiguration(
            time_model=TimeModel.PRESCRIBED_TRANSIENT
        ),
        time_s=2.0,
    )
    changed_sample = SignatureTimelineSample(
        request=changed_request,
        result=changed_result,
    )

    with pytest.raises(ValueError, match="one wavelength axis"):
        SignatureTimeline((timeline.samples[0], changed_sample))
    ####
####


def test_timeline_sample_rejects_result_bound_to_a_different_request() -> None:
    timeline = _timeline()
    changed_request = _request().model_copy(
        update={"wavelengths_m": (1.0e-6, 1.5e-6)}
    )

    with pytest.raises(ValueError, match="request digest"):
        SignatureTimelineSample(
            request=changed_request,
            result=timeline.samples[1].result,
        )
    ####
####


def test_timeline_rejects_mixed_source_position_frames() -> None:
    timeline = _timeline()
    changed_pose = timeline.samples[1].result.metadata.snapshot.source_pose.model_copy(
        update={"frame_id": "different-world"}
    )
    changed_metadata = timeline.samples[1].result.metadata.model_copy(
        update={
            "snapshot": timeline.samples[1].result.metadata.snapshot.model_copy(
                update={"source_pose": changed_pose}
            )
        }
    )
    changed_result = timeline.samples[1].result.model_copy(
        update={"metadata": changed_metadata}
    )

    with pytest.raises(ValueError, match="one source-pose frame_id"):
        SignatureTimeline(
            (
                timeline.samples[0],
                SignatureTimelineSample(timeline.samples[1].request, changed_result),
            )
        )
    ####
####


def test_timeline_gallery_closes_figure_on_save_failure(tmp_path, monkeypatch) -> None:
    import matplotlib

    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib.figure import Figure

    existing = set(plt.get_fignums())

    def fail_save(*args, **kwargs):
        raise OSError('save failed')
    ####

    monkeypatch.setattr(Figure, 'savefig', fail_save)
    with pytest.raises(OSError, match='save failed'):
        render_signature_timeline_gallery(
            _timeline(), tmp_path, wavelength_index=1,
            binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
        )
    ####
    assert set(plt.get_fignums()) == existing
####


def test_signature_timeline_gallery_preserves_exact_time_and_lineage(tmp_path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    timeline = _timeline()
    manifest = render_signature_timeline_gallery(
        timeline,
        tmp_path,
        wavelength_index=1,
        direction_indices=(2, 4),
        binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
    )

    payload = manifest.model_dump()
    assert payload["schema"] == "plume.signature.angular-timeline-gallery@1"
    assert payload["times_s"] == [0.0, 2.0]
    assert payload["selected_direction_indices"] == [2, 4]
    assert payload["source_result_ids"] == [sample.result.metadata.result_id for sample in timeline.samples]
    assert "invalid_signature_samples_are_masked_or_gapped_not_zero_filled" in payload["guardrails"]
    assert manifest.manifest_path.is_file()
    assert all((tmp_path / artifact.path).is_file() for artifact in manifest.artifacts)
    assert (tmp_path / "signature_timeline_direction_series.csv").read_text(encoding="utf-8").count("\n") == 5
####


def test_signature_timeline_gallery_renders_partial_heatmap_rows(tmp_path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    timeline = _timeline((0.0, 0.5, 1.0, 1.5, 2.0))

    manifest = render_signature_timeline_gallery(
        timeline,
        tmp_path,
        wavelength_index=1,
        binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
    )

    assert manifest.times_s == (0.0, 0.5, 1.0, 1.5, 2.0)
    assert (tmp_path / "signature_timeline_heatmaps.png").is_file()
    assert all((tmp_path / artifact.path).is_file() for artifact in manifest.artifacts)
    interactive_path = tmp_path / "signature_timeline_interactive.html"
    interactive_html = interactive_path.read_text(encoding="utf-8")
    assert 'type="range"' in interactive_html
    assert "exact samples only" in interactive_html
    assert all(sample.result.metadata.result_id in interactive_html for sample in timeline.samples)
    assert "https://" not in interactive_html
####


def test_direction_projection_rejects_numeric_overflow() -> None:
    with pytest.raises(TypeError, match='must be numeric'):
        direction_to_azimuth_elevation((10 ** 1000, 0.0, 0.0))
    ####
####


def test_signature_timeline_gallery_distinguishes_invalid_and_unsampled_bins(
    tmp_path,
) -> None:
    timeline = _timeline()
    payload = timeline.samples[1].result.model_dump(mode="python")
    payload["spectral_radiant_intensity"] = (
        (0.0, 0.0),
        (6.0, 8.0),
        (0.0, 0.0),
        (6.0, 8.0),
        (10.0, 12.0),
    )
    payload["validity_mask"] = (
        (False, False),
        (True, True),
        (False, False),
        (True, True),
        (True, True),
    )
    payload["direction_status"] = (
        SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
    )
    payload["absolute_standard_uncertainty"] = (
        (0.0, 0.0),
        (1.0, 2.0),
        (0.0, 0.0),
        (1.0, 2.0),
        (1.0, 2.0),
    )
    result = SpectralSignatureResult.model_validate(payload)
    timeline = SignatureTimeline((
        timeline.samples[0],
        SignatureTimelineSample(timeline.samples[1].request, result),
    ))

    manifest = render_signature_timeline_gallery(
        timeline,
        tmp_path,
        wavelength_index=1,
        binning=SignatureAngularBinning(azimuth_bin_count=8, elevation_bin_count=1),
    )

    assert "invalid_angular_samples_are_hatched_and_unsampled_bins_remain_blank" in (
        manifest.guardrails
    )
    assert (tmp_path / "signature_timeline_heatmaps.png").is_file()
    heatmap_cells_bytes = (
        tmp_path / "signature_timeline_heatmap_cells.csv"
    ).read_bytes()
    assert b"\r\n" not in heatmap_cells_bytes
    assert heatmap_cells_bytes.endswith(b"\n")
    with (tmp_path / "signature_timeline_heatmap_cells.csv").open(
        newline="",
        encoding="utf-8",
    ) as handle:
        cells = tuple(csv.DictReader(handle))
    ####
    with (tmp_path / "signature_timeline_direction_series.csv").open(
        newline="",
        encoding="utf-8",
    ) as handle:
        traces = tuple(csv.DictReader(handle))
    ####
    selected = {
        int(cell["azimuth_bin_index"]): cell
        for cell in cells
        if cell["time_s"] == "2.0" and cell["elevation_bin_index"] == "0"
    }

    assert selected[0]["sampled_direction_indices_json"] == "[0]"
    assert selected[0]["valid_direction_indices_json"] == "[]"
    assert selected[0]["invalid_direction_indices_json"] == "[0]"
    assert selected[1]["sampled_direction_indices_json"] == "[]"
    assert selected[1]["mean_valid_spectral_radiant_intensity_W_sr_m"] == ""
    assert selected[4]["sampled_direction_indices_json"] == "[2,4]"
    assert selected[4]["valid_direction_indices_json"] == "[4]"
    assert selected[4]["invalid_direction_indices_json"] == "[2]"
    assert selected[4]["valid_direction_standard_uncertainty_W_sr_m_json"] == "[2.0]"
    assert any(
        trace["time_s"] == "2.0"
        and trace["direction_index"] == "4"
        and trace["absolute_standard_uncertainty_w_sr_m"] == "2.0"
        and trace["valid"] == "True"
        for trace in traces
    )
    assert any(
        trace["time_s"] == "2.0"
        and trace["direction_index"] == "0"
        and trace["spectral_radiant_intensity_w_sr_m"] == ""
        and trace["valid"] == "False"
        for trace in traces
    )
####


def test_interactive_signature_timeline_gallery_preserves_masks_uncertainty_and_lineage(
    tmp_path,
) -> None:
    timeline = _timeline()
    result_payload = timeline.samples[1].result.model_dump(mode="python")
    result_payload["spectral_radiant_intensity"] = (
        (2.0, 4.0),
        (6.0, 8.0),
        (0.0, 0.0),
        (6.0, 8.0),
        (6.0, 8.0),
    )
    result_payload["validity_mask"] = (
        (True, True),
        (True, True),
        (False, False),
        (True, True),
        (True, True),
    )
    result_payload["direction_status"] = (
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OUTSIDE_APPLICABILITY),
        SampleStatus(code=SampleStatusCode.OK),
        SampleStatus(code=SampleStatusCode.OK),
    )
    result_payload["absolute_standard_uncertainty"] = (
        (0.1, 0.2),
        (0.1, 0.2),
        (0.0, 0.0),
        (0.1, 0.2),
        (0.1, 0.2),
    )
    result = SpectralSignatureResult.model_validate(result_payload)
    timeline = SignatureTimeline(
        (
            timeline.samples[0],
            SignatureTimelineSample(timeline.samples[1].request, result),
        )
    )

    output = write_interactive_signature_timeline_gallery(
        timeline,
        tmp_path / "signature_timeline.html",
        binning=SignatureAngularBinning(azimuth_bin_count=4, elevation_bin_count=2),
    )
    html = output.read_text(encoding="utf-8")
    embedded = html.split('<script id="timeline-data" type="application/json">', 1)[1]
    payload = json.loads(embedded.split("</script>", 1)[0])
    manifest = json.loads(
        (tmp_path / "signature_timeline_interactive_manifest.json").read_text(
            encoding="utf-8"
        )
    )

    assert output.is_file()
    assert payload["schema"] == SIGNATURE_TIMELINE_INTERACTIVE_SCHEMA
    assert payload["quantity"] == "spectral_radiant_intensity"
    assert payload["units"] == "W sr^-1 m^-1"
    assert payload["angular_coordinate_convention"] == {
        "azimuth": "atan2(y, x), in [-180, 180) degrees",
        "elevation": "atan2(z, hypot(x, y)), in [-90, 90] degrees",
        "positive_azimuth": "+X toward +Y",
        "positive_elevation": "XY plane toward +Z",
        "pole_azimuth_display_deg": 0,
    }
    assert payload["samples"][1]["validity_mask"][2] == [False, False]
    assert payload["samples"][1]["values_W_sr_m"][2] == [0.0, 0.0]
    assert payload["samples"][1]["absolute_standard_uncertainty_W_sr_m"][0] == [0.1, 0.2]
    assert payload["samples"][1]["absolute_standard_uncertainty_W_sr_m"][2] == [0.0, 0.0]
    assert manifest["source_samples"][1]["result_id"] == result.metadata.result_id
    assert manifest["source_samples"][1]["snapshot_id"] == result.metadata.snapshot.snapshot_id
    assert manifest["angular_coordinate_convention"] == payload[
        "angular_coordinate_convention"
    ]
    assert manifest["source_samples"][1]["provider_id"] == result.metadata.provenance.provider_id
    assert manifest["source_samples"][1]["validity_mask"][2] == [False, False]
    assert manifest["source_samples"][1]["absolute_standard_uncertainty_W_sr_m"][0] == [
        0.1,
        0.2,
    ]
    assert "temporal_interpolation:false" in html
    assert "direction_trace_interpolation:false" in html
    assert "angular_validity_mask" in html
    assert "standard_uncertainty_W_sr_m_by_sample" in html
    assert "exact position samples; X-Z projection, points only" in html
    assert "bars = declared standard uncertainty where available" in html
    assert "without solid-angle weighting" in html
    assert "blank cells have no sampled direction" in html
    assert "azimuth [deg; +X→+Y]" in html
    assert "elevation [deg; XY→+Z]" in html
    assert "Atmosphere, ray transfer, optics, and detector response are not applied" in html
    assert "this_gallery_is_not_external_validation_evidence" in payload["guardrails"]
####
