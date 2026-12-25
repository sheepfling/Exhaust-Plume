from __future__ import annotations

import pytest

from scripts.test_lanes import (
    TEST_LANE_SCHEMA,
    TEST_LANES,
    assert_lane_partition,
    lane_pytest_commands,
    lane_partition_report,
    pytest_command,
)


def test_test_lane_manifest_partitions_every_test_module_once() -> None:
    assert_lane_partition()

    report = lane_partition_report()

    assert report["schema"] == TEST_LANE_SCHEMA
    assert report["assigned_test_count"] == report["test_count"]
    assert report["empty_patterns"] == {}
    assert report["overlaps"] == {}
    assert report["unassigned"] == ()
    assert report["unexpected"] == ()
    assert report["duplicate_lane_ids"] == ()
####


def test_partition_rejects_duplicate_ids_and_non_test_files(tmp_path, monkeypatch) -> None:
    import scripts.test_lanes as lanes

    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests/test_example.py').touch()
    (tmp_path / 'tests/helper.py').touch()
    lane = lanes.TestLane('duplicate', 'purpose', 'boundary', ('tests/*.py',))
    monkeypatch.setattr(lanes, 'TEST_LANES', (lane, lane))
    report = lanes.lane_partition_report(root=tmp_path)
    assert report['unexpected'] == ('tests/helper.py',)
    assert report['duplicate_lane_ids'] == ('duplicate',)
    with pytest.raises(ValueError, match='duplicate lane IDs'):
        lanes.assert_lane_partition(root=tmp_path)
    ####
####


def test_focused_solver_lanes_have_explicit_commands_and_claim_boundaries() -> None:
    lane_ids = {lane.lane_id for lane in TEST_LANES}
    mission_command = pytest_command(("mission-time-v1",), python="python")
    planar_command = pytest_command(("planar-moc-primitives-v1",), python="python")
    axisymmetric_command = pytest_command(("axisymmetric-moc-research-v1",), python="python")
    chem0_command = pytest_command(("thermochemistry-chem0-v1",), python="python")

    assert "mission-time-v1" in lane_ids
    assert "planar-moc-primitives-v1" in lane_ids
    assert "axisymmetric-moc-research-v1" in lane_ids
    assert "thermochemistry-chem0-v1" in lane_ids
    assert mission_command[:4] == ("python", "-m", "pytest", "-q")
    assert mission_command[-1] == "tests/src/products/test_mission_timeline.py"
    assert "tests/src/models/moc/test_primitives.py" in planar_command
    assert "tests/src/models/moc/test_axisymmetric_rotational_characteristics.py" not in planar_command
    assert "tests/src/models/moc/test_axisymmetric_rotational_characteristics.py" in axisymmetric_command
    assert "tests/src/validation/test_nasa_cdv_wind_cell_averaging.py" in axisymmetric_command
    assert chem0_command[-1] == "tests/src/models/gas/test_frozen_mixture.py"
####


def test_repeated_lane_selection_does_not_repeat_tests() -> None:
    once = pytest_command(("mission-time-v1",), python="python")
    repeated = pytest_command(("mission-time-v1", "mission-time-v1"), python="python")
    assert repeated == once
####


def test_pytest_separator_is_not_forwarded_as_a_filename() -> None:
    command = pytest_command(('mission-time-v1',), python='python', extra_pytest_args=('--', '-x', '--collect-only'))
    assert command[:6] == ('python', '-m', 'pytest', '-q', '-x', '--collect-only')
    assert '--' not in command
####


@pytest.mark.parametrize('mode', ['--list', '--check'])
def test_information_modes_reject_execution_options(mode: str) -> None:
    from scripts.test_lanes import main

    with pytest.raises(SystemExit) as error:
        main((mode, '--', '-x'))
    ####
    assert error.value.code == 2

    with pytest.raises(SystemExit) as error:
        main((mode, '--lane', 'mission-time-v1'))
    ####
    assert error.value.code == 2
####


def test_all_lane_commands_are_isolated_and_strip_pytest_separator() -> None:
    commands = lane_pytest_commands(
        (
            "mission-time-v1",
            "thermochemistry-chem0-v1",
        ),
        python="python",
        extra_pytest_args=("--", "--maxfail=1"),
    )

    assert len(commands) == 2
    assert commands[0][:5] == ("python", "-m", "pytest", "-q", "--maxfail=1")
    assert commands[0][-1] == "tests/src/products/test_mission_timeline.py"
    assert commands[1][-1] == "tests/src/models/gas/test_frozen_mixture.py"
    assert set(commands[0][5:]).isdisjoint(commands[1][5:])
####
