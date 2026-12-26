#!/usr/bin/env python3
"""Run a diagnostic first-shock comparison against one digitized NASA curve.

This is a source-screening experiment, not an acceptance or calibration gate.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from math import sqrt
from pathlib import Path
from typing import TypedDict

import numpy as np

from exhaust_plume.models.gas.calorically_perfect import CaloricallyPerfectGas
from exhaust_plume.models.nozzle.contracts import AmbientInput, NozzleExitInput
from exhaust_plume.models.nozzle.exit_state import (
    derive_ambient_state,
    derive_uniform_nozzle_exit,
)
from exhaust_plume.models.shock_cells.contracts import ShockCellSolveConfig
from exhaust_plume.models.shock_cells.solve import solve_shock_cells


SAMPLE_COUNTS = (2, 4, 8, 16, 32, 64)
REFERENCE_AMBIENT_PRESSURE_PA = 101_325.0
REFERENCE_AMBIENT_TEMPERATURE_K = 289.85
DESIGN_EXIT_MACH = 2.0
DIAMETER_M = 1.0


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()
####


class _QueryState(TypedDict):
  zone_id: str
  region_type: str | None
  static_pressure_over_ambient: float
####


def _inside_polygon(x: float, y: float, points: np.ndarray) -> bool:
  inside = False
  previous = len(points) - 1
  for current in range(len(points)):
    x0, y0 = points[current]
    x1, y1 = points[previous]
    crosses = (y0 > y) != (y1 > y)
    if crosses:
      intersection_x = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
      if x < intersection_x:
        inside = not inside
      ####
    ####
    previous = current
  ####
  return inside
####


def main() -> int:
  repository = Path(__file__).resolve().parents[1]
  data_dir = repository / "docs/validation/supplements/nasa_tm_84521_mach2_beta2_centerline_v1"
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--data-dir", type=Path, default=data_dir)
  parser.add_argument(
      "--output",
      type=Path,
      default=data_dir / "basic_shock_cell_comparison_candidate.json",
  )
  args = parser.parse_args()

  metadata = json.loads((args.data_dir / "digitization_metadata.json").read_text())
  with (args.data_dir / "pressure_extrema.csv").open(
      newline="", encoding="utf-8"
  ) as stream:
    extrema = list(csv.DictReader(stream))
  ####
  if metadata["axis_calibration"].get("x_tick_values") != [-2, 33]:
    raise ValueError("Regenerate the digitized data with the corrected printed x/d origin")
  ####
  observed_peak = metadata["first_centerline_peak_proxy"]
  observed_peak_x = float(observed_peak["x_over_d"])
  first_post_peak_minimum = metadata["first_post_peak_pressure_minimum"]
  query_x = float(first_post_peak_minimum["x_over_d"])
  observed_query_pressure = float(first_post_peak_minimum["p_over_pa"])
  peak_row = next(
      row
      for row in extrema
      if row["kind"] == "maximum" and float(row["x_over_d"]) >= 1.0
  )
  minimum_row = next(
      row
      for row in extrema
      if row["kind"] == "minimum" and float(row["x_over_d"]) > observed_peak_x
  )
  if (
      abs(float(peak_row["x_over_d"]) - observed_peak_x) > 1.0e-9
      or abs(float(minimum_row["x_over_d"]) - query_x) > 1.0e-9
  ):
    raise ValueError("digitization metadata and extrema CSV do not agree")
  ####

  gas = CaloricallyPerfectGas.dry_air(gamma=1.4)
  beta = float(metadata["source_curve"]["shock_parameter_beta"])
  fully_expanded_mach = sqrt(1.0 + beta**2)
  gamma = gas.gamma
  total_to_ambient_pressure_ratio = (
      1.0 + 0.5 * (gamma - 1.0) * fully_expanded_mach**2
  ) ** (gamma / (gamma - 1.0))
  exit_static_to_ambient_pressure_ratio = (
      (1.0 + 0.5 * (gamma - 1.0) * fully_expanded_mach**2)
      / (1.0 + 0.5 * (gamma - 1.0) * DESIGN_EXIT_MACH**2)
  ) ** (gamma / (gamma - 1.0))

  ambient = derive_ambient_state(
      AmbientInput(
          pressure_Pa=REFERENCE_AMBIENT_PRESSURE_PA,
          temperature_K=REFERENCE_AMBIENT_TEMPERATURE_K,
      ),
      gas,
  )
  exit_state = derive_uniform_nozzle_exit(
      NozzleExitInput(
          mach=DESIGN_EXIT_MACH,
          total_pressure_Pa=(
              total_to_ambient_pressure_ratio * REFERENCE_AMBIENT_PRESSURE_PA
          ),
          total_temperature_K=REFERENCE_AMBIENT_TEMPERATURE_K,
          exit_radius_m=DIAMETER_M / 2.0,
      ),
      gas,
  )

  resolutions: list[dict[str, object]] = []
  final_intercept: float | None = None
  previous_intercept: float | None = None
  final_query_states: list[_QueryState] = []
  for expansion_count in SAMPLE_COUNTS:
    compression_count = max(1, expansion_count // 2)
    result = solve_shock_cells(
        ShockCellSolveConfig(
            exit=exit_state,
            ambient=ambient,
            expansion_characteristics=expansion_count,
            compression_characteristics=compression_count,
            max_cells=1,
        )
    )
    centerline_shock_vertices = [
        float(point[0] / DIAMETER_M)
        for zone in result.zones
        if zone.region_type == "ObliqueShock"
        for point in zone.vertices_xr_m
        if abs(float(point[1])) <= 1.0e-10
    ]
    if not centerline_shock_vertices:
      intercept = None
    else:
      intercept = min(centerline_shock_vertices)
    ####
    query_states: list[_QueryState] = [
        {
            "zone_id": zone.zone_id,
            "region_type": zone.region_type,
            "static_pressure_over_ambient": float(
                zone.flow.static_pressure / REFERENCE_AMBIENT_PRESSURE_PA
            ),
        }
        for zone in result.zones
        if _inside_polygon(query_x * DIAMETER_M, 1.0e-7, zone.vertices_xr_m)
    ]
    resolutions.append(
        {
            "expansion_characteristics": expansion_count,
            "compression_characteristics": compression_count,
            "status": result.status.value,
            "closed_zone_count": len(result.zones),
            "first_centerline_oblique_shock_intercept_x_over_d": intercept,
            "centerline_oblique_shock_vertices_x_over_d": sorted(
                set(centerline_shock_vertices)
            ),
            "pressure_states_at_observation_query": query_states,
        }
    )
    previous_intercept, final_intercept = final_intercept, intercept
    final_query_states = query_states
  ####

  if final_intercept is None:
    raise ValueError("the finest result did not contain a centerline shock vertex")
  ####
  if previous_intercept is None:
    raise ValueError("the previous refinement did not contain a centerline shock vertex")
  ####
  finest_state_pressure = (
      float(final_query_states[0]["static_pressure_over_ambient"])
      if len(final_query_states) == 1
      else None
  )
  feature_residual = final_intercept - observed_peak_x
  result_document = {
      "schema_id": "nasa-tm-84521-basic-shock-cell-comparison-v1",
      "status": "diagnostic-only",
      "claim_status": "not_accepted",
      "model_lane_id": "shock-cell-basic-v1",
      "source_report_id": metadata["report_id"],
      "source_data_status": metadata["status"],
      "source_data_sha256": _sha256(args.data_dir / "pressure_extrema.csv"),
      "measurement_operator_id": "operator.plot-digitized-centerline-pressure-extrema-v1",
      "model_operator_id": "operator.basic-first-oblique-shock-centerline-intercept-v1",
      "input_mapping": {
          "gamma": gamma,
          "fully_expanded_mach": fully_expanded_mach,
          "design_exit_mach": DESIGN_EXIT_MACH,
          "total_to_ambient_pressure_ratio": total_to_ambient_pressure_ratio,
          "exit_static_to_ambient_pressure_ratio": exit_static_to_ambient_pressure_ratio,
          "ambient_pressure_scale_Pa": REFERENCE_AMBIENT_PRESSURE_PA,
          "ambient_temperature_scale_K": REFERENCE_AMBIENT_TEMPERATURE_K,
          "exit_diameter_scale_m": DIAMETER_M,
          "assumptions": [
              "The report defines beta=sqrt(M_j^2-1); gamma=1.4 maps beta to fully expanded Mach.",
              "The nozzle is treated as a uniform, parallel Mach-2 exit state.",
              "Absolute pressure, temperature, and diameter are reference scales because the selected comparison uses x/d and p/p_a.",
          ],
      },
      "observed_feature": {
          "feature_id": "first_centerline_pressure_peak_proxy",
          "x_over_d": observed_peak_x,
          "p_over_pa": float(observed_peak["p_over_pa"]),
          "x_digitization_uncertainty_over_d": float(
              observed_peak["x_uncertainty_over_d"]
          ),
          "p_digitization_uncertainty_over_pa": float(
              observed_peak["p_uncertainty_over_pa"]
          ),
          "operator": observed_peak["operator"],
          "interpretation": observed_peak["interpretation"],
      },
      "predicted_feature": {
          "feature_id": "first_centerline_oblique_shock_intercept",
          "resolution_sweep": resolutions,
          "finest_x_over_d": final_intercept,
          "feature_residual_x_over_d": feature_residual,
          "absolute_relative_feature_difference": abs(feature_residual)
          / observed_peak_x,
          "last_refinement_change_x_over_d": abs(final_intercept - previous_intercept),
      },
      "pressure_amplitude_diagnostic": {
          "query_x_over_d": query_x,
          "observed_p_over_pa": observed_query_pressure,
          "observed_x_uncertainty_over_d": float(
              first_post_peak_minimum["x_uncertainty_over_d"]
          ),
          "observed_p_uncertainty_over_pa": float(
              first_post_peak_minimum["p_uncertainty_over_pa"]
          ),
          "model_p_over_pa": finest_state_pressure,
          "model_minus_observed_p_over_pa": (
              None
              if finest_state_pressure is None
              else finest_state_pressure - observed_query_pressure
          ),
          "model_zone_state_count": len(final_query_states),
          "observation_feature": "first local centerline pressure minimum following the first prominent maximum",
          "model_operator": "piecewise constant centerline zone state at the observed x/d coordinate",
          "interpretation": "This compares normalized centerline pressure at the same x/d. The observed profile varies through the first cell while the basic model returns a piecewise zone pressure.",
      },
      "acceptance": {
          "held_out": False,
          "provider_comparison_accepted": False,
          "production_claim_allowed": False,
          "reasons": [
              "This single plotted case has not been assigned to a predeclared calibration/validation/holdout split.",
              "The model assumes a uniform nozzle-exit state and a piecewise construction field.",
              "The first centerline pressure amplitude remains a distinct, source-bound comparison and is not established by the feature proxy.",
              "The source is a digitized pressure plot, not indexed raw probe samples.",
          ],
      },
  }
  args.output.parent.mkdir(parents=True, exist_ok=True)
  args.output.write_text(
      json.dumps(result_document, indent=2, ensure_ascii=False) + "\n",
      encoding="utf-8",
  )
  print(
      json.dumps(
          {
              "output": str(args.output),
              "status": result_document["status"],
              "observed_first_peak_x_over_d": observed_peak_x,
              "finest_model_shock_intercept_x_over_d": final_intercept,
              "feature_residual_x_over_d": feature_residual,
              "observed_pressure_at_query": observed_query_pressure,
              "model_pressure_at_query": finest_state_pressure,
              "claim_status": result_document["claim_status"],
          },
          indent=2,
      )
  )
  return 0
####


if __name__ == "__main__":
  raise SystemExit(main())
####
