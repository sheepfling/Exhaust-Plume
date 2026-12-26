"""Separate pressure-matched integral runs, paired by their physical exit."""

from __future__ import annotations

from itertools import pairwise
import json
from math import isclose
from pathlib import Path

from exhaust_plume.products.washed_regions import WashedCase
from scripts.coverage_probes import _exit, study_cases

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures/products'


def matched_case(case, *, crosswind_mps):
  """Transfer an exactly matched, uniform exit. Prescribe the mixing experiment."""
  state = _exit(case)
  if state.static_pressure_Pa != case.ambient_pressure_Pa or state.flow_angle_rad != 0:
    raise ValueError('A matched, axial exit is required for this integral study')
  ####
  # Prescribe dilution to twice the initial mass flow after 40 exit radii.
  # Use the same caloric properties in both streams to isolate the wind.
  extent = 40 * state.radius_m
  gas = {
    'specific_heat_JpkgK': case.gas.specific_heat_pressure_JpkgK,
    'gas_constant_JpkgK': case.gas.specific_gas_constant_JpkgK,
  }
  return WashedCase.model_validate({
    'case_id': case.case_id + ('-wind' if crosswind_mps else '-still'),
    'frame_id': 'nozzle-exit-xyz',
    'source': {
      **gas, 'position_m': (0., 0., 0.), 'velocity_mps': (state.axial_velocity_mps, 0., 0.),
      'mass_flow_kgps': state.mass_flow_rate_kgps, 'static_pressure_Pa': state.static_pressure_Pa,
      'temperature_K': state.static_temperature_K, 'exhaust_mass_fraction': 1.,
    },
    'ambient': {
      **gas, 'velocity_mps': (0., crosswind_mps, 0.), 'pressure_Pa': case.ambient_pressure_Pa,
      'temperature_K': case.ambient_temperature_K,
    },
    'max_arc_length_m': extent, 'number_of_stations': 33, 'max_step_m': extent/32,
    'entrainment_kgpspm': state.mass_flow_rate_kgps / extent,
  })
####


def washed_cases():
  base = json.loads((FIXTURES / 'visual_washed_v1.json').read_bytes())
  yield None, WashedCase.model_validate(base)
  for name, speed in (('crosswind-negative-y', -base['ambient']['velocity_mps'][1]), ('zero-crossflow', 0.)):
    yield None, WashedCase.model_validate({
      **base, 'case_id': name, 'ambient': {**base['ambient'], 'velocity_mps': (0., speed, 0.)},
    })
  ####
  demo = json.loads((FIXTURES / 'visualization_demo_cases_v1.json').read_bytes())['curved_integral']
  yield None, WashedCase.model_validate({
    'frame_id': 'source-xyz', **{k: v for k, v in demo.items() if k not in ('claim_ceiling', 'evidence_class')},
  })
  for suite, case in study_cases():
    if suite == 'ratio' and case.case_id.endswith('-matched'):
      for speed in (0., 50.):
        yield case, matched_case(case, crosswind_mps=speed)
      ####
    ####
  ####
####


def run_washed_checks():
  """Audit the actual handoff, sweep boundaries and prescribed dilution."""
  for nozzle, case in washed_cases():
    partition = case.solve()
    zones = partition.zones
    first, last = zones[0], zones[-1]
    if (partition.termination != 'DOMAIN_LIMIT' or len(zones) != case.number_of_stations
        or last.arc_length_m != case.max_arc_length_m):
      raise ValueError(f'Unexpected swept domain for {case.case_id}')
    ####
    if nozzle is not None:
      state = _exit(nozzle)
      for actual, expected in (
        (first.radius_m, state.radius_m), (first.velocity_mps[0], state.axial_velocity_mps),
        (first.mach, state.mach), (first.static_temperature_K, state.static_temperature_K),
        (first.static_pressure_Pa, state.static_pressure_Pa), (first.density_kgpm3, state.density_kgpm3),
        (first.mass_flow_kgps, state.mass_flow_rate_kgps), (last.mass_flow_kgps, 2*state.mass_flow_rate_kgps),
      ):
        if not isclose(actual, expected, rel_tol=1e-9):
          raise ValueError(f'Integral handoff mismatch for {case.case_id}')
        ####
      ####
      if case.ambient.velocity_mps[1]:
        if last.position_m[1] <= 0 or last.velocity_mps[1] <= 0:
          raise ValueError('Missing crosswind deflection')
        ####
      elif any(z.position_m[1:] != (0., 0.) or not isclose(z.position_m[0], z.arc_length_m) for z in zones):
        raise ValueError('Zero-crossflow centerline must be straight')
      ####
    ####
    for a, b in pairwise(zones):
      center = tuple((u+v)/2 for u, v in zip(a.position_m, b.position_m, strict=True))
      radius = (a.radius_m + b.radius_m)/2
      if (partition.sample_xyz(*center) != b or partition.sample_sr(b.s_min_m, radius) != b
          or partition.sample_sr(b.s_min_m, 1.000001*radius) is not None):
        raise ValueError(f'Invalid region boundary in {case.case_id}')
      ####
    ####
    yield nozzle, case, partition
  ####
####
