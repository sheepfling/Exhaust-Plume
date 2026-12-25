#!/usr/bin/env python3
"""Compare the research 2-D nozzle solve with the NASA CDV analytic profile.

The NASA tabulation is a one-dimensional analytic reference. This diagnostic
reports the near-axis cell-average difference for investigation; it does not
claim experimental validation or production eligibility.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
import json
from math import cos, fsum, pi, sqrt
from pathlib import Path

from exhaust_plume.models.gas import CaloricallyPerfectGas
from exhaust_plume.models.moc.axisymmetric_nozzle_euler import (
  AxisymmetricNozzleEulerSolveRequest,
  solve_axisymmetric_nozzle_euler,
)
from exhaust_plume.models.nozzle import AxisymmetricNozzleContour


_REFERENCE_PATH = (
  Path(__file__).resolve().parents[1]
  / 'tests'
  / 'fixtures'
  / 'validity'
  / 'nasa_cdv_supersonic_centerline_v1.json'
)
_INCH_M = 0.0254
_PSI_PA = 6894.757293168


def _reference_at(
  points: list[dict[str, float]],
  x_in: float,
) -> tuple[float, float]:
  stations = [float(point['x_in']) for point in points]
  index = bisect_right(stations, x_in) - 1
  if index < 0 or index >= len(points) - 1:
    raise ValueError('reference interpolation must remain in the tabulated range')
  ####
  first = points[index]
  second = points[index + 1]
  fraction = (x_in - stations[index]) / (stations[index + 1] - stations[index])
  pressure = float(first['static_pressure_psi']) + fraction * (
    float(second['static_pressure_psi']) - float(first['static_pressure_psi'])
  )
  mach = float(first['axial_mach']) + fraction * (
    float(second['axial_mach']) - float(first['axial_mach'])
  )
  return pressure, mach
####


def run_diagnostic(axial_cells: int, radial_cells: int) -> dict[str, object]:
  reference = json.loads(_REFERENCE_PATH.read_text())
  reference_points = reference['reference_points']
  control_inches = tuple(5.0 + 5.0 * index / 50 for index in range(51))
  x_edges_inches = tuple(
    5.0 + 5.0 * index / axial_cells for index in range(axial_cells + 1)
  )

  def area_in2(x_in: float) -> float:
    return 1.25 - 0.25 * cos((0.2 * x_in - 1.0) * pi)
  ####

  contour = AxisymmetricNozzleContour(
    geometry_id=reference['case_id'],
    x_stations_m=tuple(x_in * _INCH_M for x_in in control_inches),
    wall_radii_m=tuple(
      sqrt(area_in2(x_in) / pi) * _INCH_M for x_in in control_inches
    ),
  )
  total_pressure_Pa = (
    float(reference['conditions']['total_pressure_psi']) * _PSI_PA
  )
  fractions = tuple(index / radial_cells for index in range(radial_cells + 1))
  request = AxisymmetricNozzleEulerSolveRequest(
    contour=contour,
    gas=CaloricallyPerfectGas.dry_air(gamma=1.4),
    total_pressure_Pa=total_pressure_Pa,
    total_temperature_K=(
      float(reference['conditions']['total_temperature_rankine']) * 5.0 / 9.0
    ),
    x_edges_m=tuple(x_in * _INCH_M for x_in in x_edges_inches),
    radial_face_fractions=fractions,
    cfl_number=0.4,
    max_iterations=20_000,
    normalized_field_tolerance=1.0e-5,
    global_balance_tolerance=1.0e-5,
  )
  result = solve_axisymmetric_nozzle_euler(request)
  near_axis_profiles: list[dict[str, float]] = []
  pressure_errors: list[float] = []
  mach_errors: list[float] = []
  for axial_index, (left_m, right_m) in enumerate(
    zip(request.x_edges_m[:-1], request.x_edges_m[1:], strict=True)
  ):
    x_center_in = 0.5 * (left_m + right_m) / _INCH_M
    reference_pressure_psi, reference_mach = _reference_at(
      reference_points,
      x_center_in,
    )
    density, momentum_x, momentum_r, energy = (
      result.final_residual.conservative_states_by_axial_radial_cell[
        axial_index * radial_cells
      ]
    )
    pressure_Pa = (request.gas.gamma - 1.0) * (
      energy - 0.5 * (momentum_x**2 + momentum_r**2) / density
    )
    mach = (momentum_x / density) / sqrt(
      request.gas.gamma * pressure_Pa / density
    )
    pressure_psi = pressure_Pa / _PSI_PA
    pressure_error = abs(pressure_psi - reference_pressure_psi) / reference_pressure_psi
    mach_error = abs(mach - reference_mach) / reference_mach
    pressure_errors.append(pressure_error)
    mach_errors.append(mach_error)
    near_axis_profiles.append({
      'x_in': x_center_in,
      'pressure_ratio': pressure_Pa / total_pressure_Pa,
      'reference_pressure_ratio': (
        reference_pressure_psi
        / float(reference['conditions']['total_pressure_psi'])
      ),
      'pressure_relative_error': pressure_error,
      'axial_mach': mach,
      'reference_axial_mach': reference_mach,
      'mach_relative_error': mach_error,
    })
  ####

  return {
    'model': 'research-axisymmetric-nozzle-cdv-profile-diagnostic-v1',
    'reference_case_id': reference['case_id'],
    'reference_semantics': reference['source']['comparison_data_semantics'],
    'solver_status': result.status.value,
    'solver_converged_locally': result.converged,
    'iteration_count': result.iteration_count,
    'normalized_field_residual': result.normalized_field_residual,
    'global_balance_relative_residual': result.global_balance_relative_residual,
    'maximum_relative_entropy_parameter_deviation': (
      result.maximum_relative_entropy_parameter_deviation
    ),
    'mesh': {
      'axial_cells': axial_cells,
      'radial_cells': radial_cells,
      'near_axis_sample': 'first radial cell average, not an exact axis value',
    },
    'maximum_near_axis_pressure_relative_error': max(pressure_errors),
    'rms_near_axis_pressure_relative_error': sqrt(
      fsum(value * value for value in pressure_errors) / len(pressure_errors)
    ),
    'maximum_near_axis_axial_mach_relative_error': max(mach_errors),
    'rms_near_axis_axial_mach_relative_error': sqrt(
      fsum(value * value for value in mach_errors) / len(mach_errors)
    ),
    'near_axis_profiles': near_axis_profiles,
    'source_output_match_verified': False,
    'global_coupling_verified': False,
    'production_claim_allowed': False,
    'interpretation': (
      'component comparison only; the NASA reference is analytic rather than '
      'experimental, and this result does not validate a plume or product'
    ),
  }
####


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--axial-cells', type=int, default=50)
  parser.add_argument('--radial-cells', type=int, default=12)
  args = parser.parse_args()
  if args.axial_cells < 2 or args.radial_cells < 2:
    parser.error('axial-cells and radial-cells must both be at least two')
  ####
  print(json.dumps(run_diagnostic(args.axial_cells, args.radial_cells), indent=2))
####


if __name__ == '__main__':
  main()
####
