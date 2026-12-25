"""Reproduce the straight, equivalent-area operating points used by the roadmap."""

from __future__ import annotations

from itertools import product
from math import isfinite

from exhaust_plume import (
  AmbientInput, NozzleGeometry, Pose, VISUAL_SECTIONED_TUBE_V1, VisualSampling,
  VisualSectionedTubeRequest, default_validity_cases, derive_ambient_state,
  derive_nozzle_exit_from_geometry, evaluate_nozzle_case,
)
from exhaust_plume.models.shock_cells import ShockCellSolveConfig, solve_shock_cells
from exhaust_plume.products import (
  GrayRadiationProfile, ModelSignatureSampling, ModelVisualizationLane,
  evaluate_model_signature, standardize_model_visualization,
)
from exhaust_plume.providers import ShockCellVisualDefinition, ShockCellVisualProvider
from exhaust_plume.validation.lane_contracts import validate_straight_visual_result


def _exit(case):
  return derive_nozzle_exit_from_geometry(
    case.geometry, total_pressure_Pa=case.total_pressure_Pa,
    total_temperature_K=case.total_temperature_K, gas=case.gas,
  )
####


def study_cases():
  """Keep the 15 existing cases and cross their geometries and gas/temperature pairs."""

  original = default_validity_cases()
  profiles = {c.geometry.geometry_id: c for c in original}
  pressures = sorted({c.ambient_pressure_Pa for c in original}, reverse=True)
  sources = list(profiles.values())
  for t, a, g in product(range(len(sources)), repeat=3):
    throat = sources[t].geometry.throat
    ratio = sources[a].geometry.area_ratio
    prefix = f'T{t + 1}-A{a + 1}-G{g + 1}'
    geometry = NozzleGeometry(
      geometry_id=f'T{t + 1}-A{a + 1}', throat=throat, exit_area_m2=throat.area_m2 * ratio,
    )
    base = sources[g].model_copy(update={'geometry': geometry})
    pe = _exit(base).static_pressure_Pa
    for i, pressure in enumerate(pressures, 1):
      if t == a == g:
        case = next(c for c in original if c.geometry == sources[g].geometry and c.ambient_pressure_Pa == pressure)
        yield 'baseline', case
      else:
        yield 'crossed', base.model_copy(update={'case_id': f'{prefix}-P{i}', 'ambient_pressure_Pa': pressure})
      ####
    ####
    for name, target in (('over', 0.85), ('matched', 1.0), ('under', 1.2)):
      yield 'ratio', base.model_copy(update={'case_id': f'{prefix}-{name}', 'ambient_pressure_Pa': pe / target})
    ####
  ####
####


def _visual(state, ambient):
  definition = ShockCellVisualDefinition(nozzle_radius_m=state.radius_m)
  request = VisualSectionedTubeRequest(
    output_frame_id=definition.plume_frame_id,
    sampling=VisualSampling(maximum_section_count=16, maximum_axial_extent_m=8.0),
    requested_channels=('core_radius_fraction', 'opacity_weight'),
  )
  session = ShockCellVisualProvider().create_session(definition=definition)
  try:
    snapshot = session.create_snapshot(
      time_s=0.0,
      source_pose=Pose(frame_id='world', translation_m=(0., 0., 0.), rotation_xyzw=(0., 0., 0., 1.)),
      dynamic_state={'nozzle_exit': state}, ambient_state={'ambient': ambient},
    )
    result = snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
    report = validate_straight_visual_result(result, request, expected_output_frame_id=definition.plume_frame_id)
    if (report.status != 'passed' or report.section_count != 16
        or result.metadata.applicability.status.value != 'marginal'):
      raise ValueError(f'Invalid visual result: {report}')
    ####
    return result.metadata.applicability.status.value
  finally:
    session.close()
  ####
####


def _signature(state, ambient, case):
  # A caller-supplied gray fixture exercises the bridge independently of the
  # appearance-only visual provider. No spectral prediction from gas state.
  solved = solve_shock_cells(ShockCellSolveConfig(
    exit=state, ambient=ambient, max_cells=case.max_cells,
    expansion_characteristics=case.expansion_characteristics,
    compression_characteristics=case.compression_characteristics,
    pressure_match_rtol=case.pressure_match_rtol,
  ))
  bundle = standardize_model_visualization(solved, lane=ModelVisualizationLane.BASIC_SHOCK_CELL)
  result = evaluate_model_signature(
    bundle,
    GrayRadiationProfile(
      wavelengths_m=(1e-6, 2e-6, 3e-6), source_function_w_sr_m=(2., 3., 4.),
      absorption_coefficient_per_m=(0.5, 1., 1.5), profile_id='test-gray-profile',
    ),
    sampling=ModelSignatureSampling(
      source_to_observer_directions=((1., 0., 0.), (0., 1., 0.)), transverse_sample_count=7,
    ),
  )
  values = result.spectral_radiant_intensity
  if (len(values) != 2 or not all(len(row) == 3 for row in values)
      or not all(all(row) for row in result.validity_mask)
      or not all(isfinite(x) and x >= 0 for row in values for x in row)
      or not any(x > 0 for row in values for x in row)
      or result.metadata.claims.radiation.value != 'gray_approximate'
      or result.metadata.provenance.metadata['production_claim_allowed'] != 'false'):
    raise ValueError('Invalid synthetic gray signature')
  ####
  return 'synthetic'
####


def run_probes():
  """Keep rejected points in the denominator and gate each downstream probe."""

  for suite, case in study_cases():
    assessment = evaluate_nozzle_case(case)
    row = assessment.model_dump(mode='json')
    row['suite'] = suite
    row['reasons'] = ' / '.join(row['reasons'])
    row.update(shape='straight', nozzle='round', gas='perfect', time='steady', fpa='no resolved rays')
    row['visual'] = row['signature'] = 'blocked'
    if row['validity_status'] != 'outside':
      state = _exit(case)
      ambient = derive_ambient_state(
        AmbientInput(pressure_Pa=case.ambient_pressure_Pa, temperature_K=case.ambient_temperature_K), case.gas,
      )
      row['visual'] = _visual(state, ambient)
      row['signature'] = _signature(state, ambient, case) if row['zone_count'] else 'no zones'
    ####
    yield {k: format(v, '.9g') if isinstance(v, float) else v for k, v in row.items()}
  ####
####
