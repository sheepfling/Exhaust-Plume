"""Reproduce the straight, equivalent-area operating points used by the roadmap."""

from __future__ import annotations

from fractions import Fraction
from itertools import pairwise, product
from math import fsum, isclose, isfinite

from exhaust_plume import (
  AmbientInput, NozzleGeometry, VISUAL_SECTIONED_TUBE_V1, VisualSampling,
  VisualSectionedTubeRequest, default_validity_cases, derive_ambient_state,
  derive_nozzle_exit_from_geometry, evaluate_nozzle_case,
)
from exhaust_plume.contracts import (
  AxisymmetricZoneFieldRequest, SPATIAL_AXISYMMETRIC_ZONE_FIELD_CAPABILITY,
  SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1,
)
from exhaust_plume.geometry import polygon_signed_area
from exhaust_plume.models.shock_cells import ShockCellSolveConfig, solve_shock_cells
from exhaust_plume.products import (
  GrayRadiationProfile, ModelSignatureSampling, ModelVisualizationLane,
  evaluate_model_signature, standardize_model_visualization,
)
from exhaust_plume.products._region_geometry import overlap_pairs
from exhaust_plume.products._visual_regions import region_snapshot
from exhaust_plume.products.region_partition import build_region_partition
from exhaust_plume.providers import ShockCellVisualDefinition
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


def _visual(snapshot, state):
  definition = ShockCellVisualDefinition(nozzle_radius_m=state.radius_m)
  request = VisualSectionedTubeRequest(
    output_frame_id=definition.plume_frame_id,
    sampling=VisualSampling(maximum_section_count=16, maximum_axial_extent_m=8.0),
    requested_channels=('core_radius_fraction', 'opacity_weight'),
  )
  result = snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
  report = validate_straight_visual_result(result, request, expected_output_frame_id=definition.plume_frame_id)
  if (report.status != 'passed' or report.section_count != 16
      or result.metadata.applicability.status.value != 'marginal'):
    raise ValueError(f'Invalid visual result: {report}')
  ####
  return result
####


def _regions(snapshot, tube, solved):
  """Check the typed native region field against the independent solver run."""
  field = snapshot.evaluate(SPATIAL_AXISYMMETRIC_ZONE_FIELD_V1, AxisymmetricZoneFieldRequest())
  metadata = field.metadata
  if (metadata.snapshot != tube.metadata.snapshot
      or metadata.output_frame_id != tube.metadata.output_frame_id
      or metadata.provenance.model_lineage_id != 'shock-cell-basic-v1'
      or metadata.applicability.status.value != 'marginal'):
    raise ValueError('Spatial region metadata does not match the requested basic study')
  ####
  for zone, source in zip(field.zones, solved.zones, strict=True):
    if (zone.zone_id != source.zone_id or zone.cell_index != source.cell_index
        or zone.polygon_xr_m != tuple(map(tuple, source.vertices_xr_m))
        or not zone.region_label or zone.region_label != source.region_label
        or zone.region_type != source.region_type or zone.phase != source.region_type
        or zone.shock_angle_rad != source.shock_angle_rad or zone.turn_angle_rad != source.turn_angle_rad
        or zone.static_pressure_Pa != source.flow.static_pressure
        or zone.static_temperature_K != source.flow.static_temperature
        or zone.density_kgpm3 != source.flow.static_density or zone.mach != source.flow.mach):
      raise ValueError(f'Spatial region differs from source zone {source.zone_id}')
    ####
  ####
  return field
####


def _signature(solved):
  # A caller-supplied gray fixture exercises the bridge independently of the
  # appearance-only visual provider. No spectral prediction from gas state.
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


def _exact_area(polygon):
  # Independent of the floating shoelace diagnostic, use the exact rational
  # represented by each binary coordinate to detect even subpixel gaps.
  vertices = [(Fraction(x), Fraction(r)) for x, r in polygon]
  return sum(a*d - b*c for (a, b), (c, d) in pairwise([*vertices, vertices[0]])) / 2
####


def _raw_terminal_areas(field, partition, pairs):
  """Measure the original terminal hole relative to its intended outer slipline.

  For reversed axis intercepts, the two oblique edges cross. The triangle
  above the crossing is absent and the one below it is covered twice.
  Check these areas against the independent raw perimeter and polygon sum.
  """
  polygons = [zone.polygon_xr_m for zone in field.zones]
  end, j, _ = polygons[-1]
  k = (end[0], 0.0)
  outline = list(partition.outline_xr_m)
  terminal = outline.index(partition.zones[-1].polygon_xr_m[-1])
  outline[terminal:terminal+2] = [k, end]
  total = polygon_signed_area(outline)
  missing = duplicate = 0.0
  if pairs:
    if pairs != ((field.zones[-2].zone_id, field.zones[-1].zone_id),):
      raise ValueError('Unexpected raw overlap outside terminal construction')
    ####
    _, g, h = polygons[-2]
    if not g[0] < j[0] < h[0] < end[0]:
      raise ValueError('Expected reversed terminal axis intercepts')
    ####
    descending = g[1] / (h[0] - g[0])
    rising = (end[1] - j[1]) / (end[0] - j[0])
    offset = (descending*(h[0] - j[0]) - j[1]) / (descending + rising)
    crossing = (j[0] + offset, j[1] + rising*offset)
    missing = abs(polygon_signed_area((g, crossing, end)))
    duplicate = abs(polygon_signed_area((j, h, crossing)))
  ####
  covered = fsum(abs(polygon_signed_area(p)) for p in polygons)
  if not isclose(covered + missing - duplicate, total, rel_tol=1e-12):
    raise ValueError('Raw region areas do not reconcile with the intended first-cell outline')
  ####
  return missing, duplicate, missing / total
####


def run_probes():
  """Keep rejected points in the denominator and gate each downstream probe."""

  for suite, case in study_cases():
    assessment = evaluate_nozzle_case(case)
    row = assessment.model_dump(mode='json')
    row['suite'] = suite
    row['reasons'] = ' / '.join(row['reasons'])
    row.update(shape='straight', nozzle='round', gas='perfect', time='steady', fpa='no resolved rays')
    row['visual'] = row['signature'] = row['regions'] = 'blocked'
    row.update(region_result_id='', overlapping_pairs=0)
    row.update(partition='blocked', partition_zone_count=0, raw_gap_m2=None, raw_overlap_m2=None,
               raw_gap_fraction=None, partition_area_m2=None, partition_relative_area_error=None,
               partition_gap_m2=None, partition_overlapping_pairs=None, partition_end_x_m=None, raw_end_x_m=None)
    partition = None
    field = None
    pairs = ()
    if row['validity_status'] != 'outside':
      state = _exit(case)
      ambient = derive_ambient_state(
        AmbientInput(pressure_Pa=case.ambient_pressure_Pa, temperature_K=case.ambient_temperature_K), case.gas,
      )
      with region_snapshot(case, state, ambient) as snapshot:
        tube = _visual(snapshot, state)
        row['visual'] = tube.metadata.applicability.status.value
        if snapshot.supports(SPATIAL_AXISYMMETRIC_ZONE_FIELD_CAPABILITY) != bool(assessment.zone_count):
          raise ValueError(f'{case.case_id}: spatial capability disagrees with the zone count')
        ####
        if assessment.zone_count:
          solved = solve_shock_cells(ShockCellSolveConfig(
            exit=state, ambient=ambient, max_cells=case.max_cells,
            expansion_characteristics=case.expansion_characteristics,
            compression_characteristics=case.compression_characteristics,
            pressure_match_rtol=case.pressure_match_rtol,
          ))
          field = _regions(snapshot, tube, solved)
          if len(field.zones) != assessment.zone_count:
            raise ValueError(f'{case.case_id}: spatial field has an unexpected number of regions')
          ####
          pairs = overlap_pairs(field.zones)
          row.update(regions='mapped', region_result_id=field.metadata.result_id, overlapping_pairs=len(pairs))
          partition = build_region_partition(case, state, field)
          missing, duplicate, fraction = _raw_terminal_areas(field, partition, pairs)
          area = polygon_signed_area(partition.outline_xr_m)
          covered = fsum(polygon_signed_area(z.polygon_xr_m) for z in partition.zones)
          # Check the area independently after verifying paired edges.
          gap = _exact_area(partition.outline_xr_m) - sum(_exact_area(z.polygon_xr_m) for z in partition.zones)
          intersections = overlap_pairs(partition.zones)
          if gap or intersections:
            raise ValueError(f'{case.case_id}: incomplete partition or overlapping regions')
          ####
          row.update(partition='unique', partition_zone_count=len(partition.zones),
                     raw_gap_m2=missing, raw_overlap_m2=duplicate, raw_gap_fraction=fraction,
                     partition_area_m2=area, partition_relative_area_error=abs(covered-area)/area,
                     partition_gap_m2=float(gap), partition_overlapping_pairs=len(intersections),
                     partition_end_x_m=partition.zones[-1].polygon_xr_m[0][0],
                     raw_end_x_m=field.zones[-1].polygon_xr_m[0][0])
          row['signature'] = _signature(solved)
        else:
          row.update(regions='no zones', partition='no zones', signature='no zones')
        ####
      ####
    ####
    # The page carries full-precision inputs and the unmodified typed result.
    # Keep these nested values out of the operating-point CSV.
    row['region_data'] = {
      'case': case.model_dump(mode='json'),
      'field': field.model_dump(mode='json') if field is not None else None,
      'overlaps': pairs,
      'partition': partition.model_dump(mode='json') if partition is not None else None,
    }
    yield {k: format(v, '.9g') if isinstance(v, float) else v for k, v in row.items()}
  ####
####
