"""Unique ownership in a curved top-hat plume and its straight limit."""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise
import json
from math import cos, sin, sqrt
from pathlib import Path

import numpy as np
import pytest

from exhaust_plume import (
  AmbientState, ConstantEntrainment, CurvedPlumeOptions, CurvedPlumeSource,
  CurvedPlumeTermination, UniformAmbientField, solveCurvedPlume,
)
from exhaust_plume.products.washed_regions import WashedPartition, build_washed_partition, load_washed_partition


FIXTURE = Path(__file__).resolve().parents[3] / 'fixtures/products/visual_washed_v1.json'


def _flow(*, rotated=False, straight=False):
  rotation = np.array(((2, -1, 2), (2, 2, -1), (-1, 2, 2))) / 3 if rotated else np.eye(3)
  source = CurvedPlumeSource(
    position_m=np.array((3., -2., 1.)) if rotated else np.zeros(3),
    velocity_mps=rotation @ (80., 0., 0.), mass_flow_kgps=0.7, temperature_K=720., static_pressure_Pa=72000.,
  )
  ambient = AmbientState.fromIdealGas(
    velocity_mps=rotation @ (0., 0., 17.), pressure_Pa=72000., temperature_K=278.,
  )
  return solveCurvedPlume(
    source=source, ambient_field=UniformAmbientField(ambient),
    entrainment_model=ConstantEntrainment(0. if straight else 0.35),
    options=CurvedPlumeOptions(max_arc_length_m=4., number_of_stations=5),
  )
####


def _partition(result):
  return build_washed_partition(result, case_id='flow', frame_id='source-local')
####


def test_washed_fixture_roundtrip_keeps_exact_station_samples():
  original = load_washed_partition(FIXTURE)
  partition = WashedPartition.model_validate_json(original.model_dump_json())
  assert partition == original
  assert (partition.model_id, partition.termination) == ('washed-integral-partition-v1', 'DOMAIN_LIMIT')
  assert len({z.zone_id for z in partition.zones}) == len(partition.zones) >= 2
  for zone in partition.zones:
    assert partition.sample_xyz(*zone.position_m) == zone
    assert partition.sample_sr(zone.arc_length_m, zone.radius_m) == zone
  ####
  # Reconstruct the wall from the two stations, including fractional arc lengths.
  for a, b in pairwise(partition.zones):
    s, r = 0.9*a.arc_length_m + 0.1*b.arc_length_m, 0.9*a.radius_m + 0.1*b.radius_m
    assert partition.sample_sr(s, r) == a
    assert partition.sample_sr(s, r*(1 + 1e-10)) is None
  ####
####


def test_washed_rejects_shifted_shared_midpoint():
  raw = _partition(_flow()).model_dump(mode='json')
  zones = raw['zones']
  # Contiguous windows alone are insufficient if the shared seam moves.
  zones[0]['s_max_m'] = zones[1]['s_min_m'] = zones[0]['s_max_m'] * 1.1
  with pytest.raises(ValueError, match='midpoint'):
    WashedPartition.model_validate(raw)
  ####
####


@pytest.mark.parametrize(('group', 'key', 'value'), (
  ('ambient', 'pressure_Pa', 70000.),
  ('source', 'specific_heat_JpkgK', 200.),
  ('source', 'velocity_mps', [0., 0., 0.]),
))
def test_washed_rejects_invalid_operating_inputs(tmp_path, group, key, value):
  data = json.loads(FIXTURE.read_text(encoding='utf-8'))
  data[group][key] = value
  path = tmp_path / 'invalid.json'
  path.write_text(json.dumps(data), encoding='utf-8')
  with pytest.raises(ValueError):
    load_washed_partition(path)
  ####
####


@pytest.mark.parametrize('rotated', [False, True])
def test_washed_nonuniform_station_states_and_swept_disk_ownership(rotated):
  flow = _flow(rotated=rotated)
  stations = flow.stations[:2] + flow.stations[3:]
  partition = _partition(replace(flow, stations=stations))
  assert (partition.case_id, partition.output_frame_id) == ('flow', 'source-local')
  for station, zone in zip(stations, partition.zones, strict=True):
    assert zone.position_m == tuple(station.position_m)
    assert zone.velocity_mps == tuple(station.velocity_mps)
    assert (zone.arc_length_m, zone.radius_m) == (station.arc_length_m, station.radius_m)
    assert (zone.static_temperature_K, zone.static_pressure_Pa) == (station.temperature_K, station.pressure_Pa)
    assert (zone.mass_flow_kgps, zone.exhaust_mass_fraction) == (station.mass_flow_kgps, station.exhaust_mass_fraction)
    assert zone.density_kgpm3 == station.density_kgpm3
    gamma = station.specific_heat_JpkgK / (station.specific_heat_JpkgK - station.gas_constant_JpkgK)
    assert zone.mach == pytest.approx(station.speed_mps / sqrt(gamma * station.pressure_Pa / station.density_kgpm3))
  ####
  for index, (a, b) in enumerate(pairwise(stations)):
    left, right = partition.zones[index:index+2]
    assert left.s_max_m == right.s_min_m == (a.arc_length_m + b.arc_length_m) / 2
    for t in (0.25, 0.5 - 1e-8, 0.5, 0.5 + 1e-8, 0.75):
      s = (1-t)*a.arc_length_m + t*b.arc_length_m
      center = (1-t)*a.position_m + t*b.position_m
      tangent = (1-t)*a.tangent + t*b.tangent
      # Use a radial direction in the bend plane so an incorrect normal matters.
      radial = np.cross(np.cross(a.tangent, b.tangent), tangent)
      radial /= np.linalg.norm(radial)
      radius = (1-t)*a.radius_m + t*b.radius_m
      for scale in (0., 1. - 1e-8, 1., 1. + 1e-8):
        expected = None if scale > 1 else (left if t < 0.5 else right)
        assert partition.sample_sr(s, scale*radius) == expected
        assert partition.sample_xyz(*(center + scale*radius*radial)) == expected
      ####
    ####
  ####
####


def test_washed_straight_limit_has_flat_caps_and_finite_queries():
  partition = _partition(_flow(straight=True))
  first, last = partition.zones[0], partition.zones[-1]
  assert partition.sample_xyz(0., 0., first.radius_m) == first
  assert partition.sample_xyz(*last.position_m) == last
  assert partition.sample_xyz(-1e-9, 0., 0.) is None
  assert partition.sample_xyz(last.position_m[0] + 1e-9, 0., 0.) is None
  assert partition.sample_sr(-1e-9, 0.) is None
  assert partition.sample_sr(last.arc_length_m + 1e-9, 0.) is None
  assert partition.sample_sr(1., -1e-9) is None
  for bad in (float('nan'), float('inf')):
    with pytest.raises(ValueError):
      partition.sample_xyz(0., 0., bad)
    ####
    with pytest.raises(ValueError):
      partition.sample_sr(bad, 0.)
    ####
  ####
####


def test_washed_rejects_inconsistent_state_failed_solve_and_nonlocal_fold():
  flow = _flow(straight=True)
  first = flow.stations[0]
  with pytest.raises(ValueError, match='successful solve'):
    _partition(replace(flow, termination=CurvedPlumeTermination.NUMERICAL_FAILURE))
  ####
  with pytest.raises(ValueError, match='at least two stations'):
    _partition(replace(flow, stations=(first,)))
  ####
  with pytest.raises(ValueError, match='ideal-gas'):
    _partition(replace(flow, stations=(replace(first, pressure_Pa=2*first.pressure_Pa), *flow.stations[1:])))
  ####
  # Each short arc points forward locally, but the final station has passed
  # behind the inlet plane. Adjacent-only separation checks miss this fold.
  folded = []
  for station in flow.stations:
    s = station.arc_length_m
    velocity = station.speed_mps * np.array((cos(s), sin(s), 0.))
    folded.append(replace(
      station, position_m=np.array((sin(s), 1-cos(s), 0.)), velocity_mps=velocity,
      momentum_flux_N=station.mass_flow_kgps*velocity, relative_velocity_mps=velocity - station.ambient_velocity_mps,
    ))
  ####
  with pytest.raises(ValueError, match='separate swept disks at station 0'):
    _partition(replace(flow, stations=tuple(folded)))
  ####
####
