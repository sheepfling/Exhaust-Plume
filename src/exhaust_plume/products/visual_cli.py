"""Command-line entry point for the visual-product MVP."""

from __future__ import annotations

from argparse import ArgumentParser, Namespace
import json
from math import isfinite
from pathlib import Path
import sys

from exhaust_plume.contracts.errors import ProviderError
from exhaust_plume.models.plume.full_source import WindFrame
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_full import export_full, sizing_summary
from exhaust_plume.products._visual_regions import export_partition, export_regions
from exhaust_plume.products._visual_train import export_train
from exhaust_plume.products._visual_washed import export_washed
from exhaust_plume.products.plume_thresholds import GasLimit, QUANTITIES
from exhaust_plume.products.workflow_visual import (
  build_sectioned_tube_mesh,
  evaluate_visual_definition,
  load_straight_visual_definition,
  render_visual_preview,
  write_visual_mesh_json,
  write_visual_obj,
  write_visual_result_json,
)
from exhaust_plume.util.arg_util import getRangeLimitedType
from exhaust_plume.validation.envelope import NozzleValidityCase


def _export_zones(args: Namespace, time_s: float) -> tuple[Path, ...]:
  preview = not args.no_preview
  sample_xyz = None if args.sample_xyz is None else tuple(args.sample_xyz)
  if args.mode == 'full':
    frame = None
    if any(v is not None for v in (args.wind_from, args.vehicle_speed, args.air_velocity, args.nozzle_velocity)):
      speed, angle = args.wind_from or (0., 0.)
      heading = WindFrame.from_heading(speed, angle, args.vehicle_speed or 0.)
      x, y, z = args.air_velocity or heading.air_mps
      u, v, w = args.nozzle_velocity or heading.nozzle_mps
      frame = WindFrame(air_mps=(x, y, z), nozzle_mps=(u, v, w))
    ####
    return export_full(
      args.config, args.output_dir, preview=preview, compare_still=bool(args.compare_still), sample_xyz=sample_xyz,
      sample_sr_point=None if args.sample_sr is None else tuple(args.sample_sr),
      channel=args.channel if args.channel is not None else 'temperature', segments=args.ring_segments or 40,
      split_regions=bool(args.split_regions), align_exhaust=bool(args.align_exhaust), pressure_checks=bool(args.pressure_checks),
      fine_pressure_checks=bool(args.fine_pressure_checks), extended_pressure_checks=bool(args.extended_pressure_checks),
      pressure_budget=tuple(args.pressure_budget) if args.pressure_budget else None,
      pressure_tolerance=args.pressure_tolerance, persistence_cells=args.persistence_cells,
      mixing_resolution=None if args.mixing_resolution is None else (args.mixing_resolution[0], args.mixing_resolution[1]),
      nozzle_family=args.nozzle_family, area_ratio=args.area_ratio, throat_area_m2=args.throat_area, lip_angle_deg=args.lip_angle,
      minimum_exhaust=args.minimum_exhaust, exit_diameter_m=args.exit_diameter, free_density_ratio=args.free_density_ratio,
      angular_expansion=bool(args.angular_expansion), minimum_bend_radii=args.minimum_bend_radii, sonic_start=args.sonic_start,
      velocity_deficit=bool(args.velocity_deficit),
      pressure_grids=None if args.pressure_grids is None else tuple(args.pressure_grids),
      mixed_start=None if args.mixed_start is None else (args.mixed_start[0], args.mixed_start[1]),
      altitude_km=args.altitude_km, ambient_pressure_Pa=args.ambient_pressure,
      ambient_temperature_K=args.ambient_temperature, total_pressure_Pa=args.total_pressure,
      total_temperature_K=args.total_temperature, gamma=args.gamma,
      mixing_limits=tuple(args.mixing_limits) if args.mixing_limits else None,
      coflow_mps=args.coflow, counterflow_mps=args.counterflow, allow_turn=bool(args.allow_turn), wind_frame=frame,
      export_selection_glb=bool(args.selection_glb),
      conditions=tuple(GasLimit(name, op, float(v)) for name, op, v in (args.where or ())),
      crosswind_mps=None if args.crosswind is None else (args.crosswind[0], args.crosswind[1]),
    )
  ####
  if args.mode == 'train':
    return export_train(
      args.config, args.output_dir, preview=preview, sample_xyz=sample_xyz,
      sample_xr=None if args.sample_xr is None else tuple(args.sample_xr),
    )
  ####
  if args.mode == 'washed':
    return export_washed(args.config, args.output_dir, preview=preview, sample_xyz=sample_xyz)
  ####
  case = NozzleValidityCase.model_validate_json(args.config.read_bytes(), strict=True)
  if args.mode == 'partition':
    return export_partition(
      case, args.output_dir, time_s=time_s, preview=preview,
      sample_xr=None if args.sample_xr is None else tuple(args.sample_xr), sample_xyz=sample_xyz,
    )
  ####
  paths, overlap_count = export_regions(case, args.output_dir, time_s=time_s, preview=preview)
  if overlap_count:
    print(
      f'Warning for {case.case_id} — regions overlap and do not form a partition. '
      'See visual_regions_case.json for affected zones.',
      file=sys.stderr,
    )
  ####
  return paths
####


def main(argv: list[str] | None = None) -> int:
  parser = ArgumentParser(description='Export a straight sectioned tube, raw plume regions, a straight partition, a shock train, a washed plume or full plume regions.')
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--full', dest='mode', action='store_const', const='full',
                    help='Full straight or washed regions, dilution extent, SI fields and colored GLB solid and cutaway.')
  mode.add_argument('--regions', dest='mode', action='store_const', const='regions',
                    help='Solve one nozzle case and export axial/radial regions as JSON, CSV and offline HTML.')
  mode.add_argument('--partition', dest='mode', action='store_const', const='partition',
                    help='Export a supported one-cell partition as JSON, CSV and offline HTML.')
  mode.add_argument('--train', dest='mode', action='store_const', const='train',
                    help='March a steady annular shock train and export profiles, cell metrics and offline HTML.')
  mode.add_argument('--washed', dest='mode', action='store_const', const='washed',
                    help='Export a steady washed plume as JSON, CSV and offline HTML.')
  sample = parser.add_mutually_exclusive_group()
  sample.add_argument('--sample-sr', nargs=2, type=getRangeLimitedType(float), metavar=('S', 'R'),
                      help='With --full, query arc length S and radius R in metres.')
  sample.add_argument('--sample-xr', nargs=2, type=getRangeLimitedType(float), metavar=('X', 'R'),
                      help='With --partition or --train, record the zone state or outside status at axial X and radius R in metres in the case JSON.')
  sample.add_argument('--sample-xyz', nargs=3, type=getRangeLimitedType(float), metavar=('X', 'Y', 'Z'),
                      help='With --partition, --train, --full or --washed, record the zone state or outside status at the given Cartesian point in metres in the case JSON.')
  parser.add_argument('--config', required=True, type=Path,
                      help='JSON straight visual definition, NozzleValidityCase (--regions or --partition), train case (--train) washed case (--washed) or full plume case (--full).')
  parser.add_argument('--output-dir', default=Path('visual-output'), type=Path)
  parser.add_argument('--maximum-section-count', type=getRangeLimitedType(int, min_val=2), default=None)
  parser.add_argument('--ring-segments', type=getRangeLimitedType(int, min_val=3), help='Tube mesh segments per ring (default 24). For --full choose 8–512 (default 40).')
  parser.add_argument('--exit-diameter', type=float, metavar='METRES',
                      help='With --full, set exit diameter. The area ratio stays fixed unless given a new ratio or throat area.')
  parser.add_argument('--throat-area', type=float, metavar='M2',
                      help='With --full, set circular throat area in square metres.')
  parser.add_argument('--area-ratio', type=float, metavar='RATIO',
                      help='With --full, set exit area divided by throat area. One gives a converging opening.')
  parser.add_argument('--nozzle-family', choices=('round', 'cone', 'bell', 'wide'),
                      help='With --full, choose a circular wall family. Round means a parallel exit or a converging opening.')
  parser.add_argument('--lip-angle', type=float, metavar='DEGREES',
                      help='With --full, set the actual wall tangent at the exit. A positive angle on a round nozzle selects a cone.')
  parser.add_argument('--altitude-km', type=float, metavar='KM',
                      help='With --full, use uniform dry air at this geopotential altitude (0 to 84.852 km).')
  parser.add_argument('--ambient-pressure', type=float, metavar='PA',
                      help='With --full, set uniform ambient pressure in Pa (zero for vacuum).')
  parser.add_argument('--ambient-temperature', type=float, metavar='K',
                      help='With --full, set uniform ambient temperature in K.')
  air = parser.add_mutually_exclusive_group()
  air.add_argument('--wind-from', nargs=2, type=float, metavar=('MPS', 'DEG'),
                   help='With --full, wind speed and direction from the nose of a vehicle heading along -x.'
                   ' 0 degrees from ahead, 90 toward +y, 180 from behind, 270 toward -y.')
  air.add_argument('--air-velocity', nargs=3, type=float, metavar=('X', 'Y', 'Z'),
                   help='With --full, replace the wind using air velocity in m/s. Positive x follows the exhaust.'
                   ' Subtract the nozzle velocity in the same axes. An omitted vector is zero.')
  motion = parser.add_mutually_exclusive_group()
  motion.add_argument('--vehicle-speed', type=float, metavar='MPS',
                      help='With --full, forward speed in m/s for a vehicle with an aft-facing nozzle (-x motion).')
  motion.add_argument('--nozzle-velocity', nargs=3, type=float, metavar=('X', 'Y', 'Z'),
                      help='With --full, use the nozzle velocity in m/s in the axes of --air-velocity.'
                      ' With no air velocity the surroundings are stationary in this frame.')
  parser.add_argument('--crosswind', nargs=2, type=float, metavar=('Y', 'Z'),
                      help='With --full, set signed transverse wind components in m/s, preserving axial flow.')
  parser.add_argument('--coflow', type=float, metavar='MPS',
                      help='With --full, set a following stream along positive x, preserving transverse wind.')
  parser.add_argument('--counterflow', type=float, metavar='MPS',
                      help='With --full, add an opposing speed in m/s. Keeps transverse air. Use --crosswind 0 0 for axial wind.')
  parser.add_argument('--allow-turn', action='store_true', default=None,
                      help='With opposing and transverse air, try free advection after pressure transfer.'
                           ' Requires separated disks and local mixing limits.')
  parser.add_argument('--total-pressure', type=float, metavar='PA',
                      help='With --full, set reservoir total pressure in Pa.')
  parser.add_argument('--total-temperature', type=float, metavar='K',
                      help='With --full, set reservoir total temperature in K.')
  parser.add_argument('--gamma', type=float, metavar='RATIO',
                      help='With --full, set the constant heat capacity ratio of the nozzle gas. Ambient gas is unchanged.')
  parser.add_argument('--mixing-limits', nargs=3, type=float, metavar=('FRACTION', 'K', 'MPS'),
                      help='With --full, set maximum exhaust mass fraction, temperature difference and relative speed at the mixing endpoint.')
  parser.add_argument('--compare-still', action='store_true', default=None,
                      help='With --full and a nonzero wind, also solve still air and compare both sizes, gas properties and cells.')
  parser.add_argument('--summary', action='store_true', default=None,
                      help='With --full, print the regional sizes, gas properties, pressure result and limits.')
  parser.add_argument('--free-density-ratio', type=float, metavar='RATIO',
                      help='With --full in a rarefied ambient or vacuum, stop the expansion at this fraction of exit density or an earlier model limit.')
  parser.add_argument('--split-regions', action='store_true', default=None,
                      help='With --full, also write whole and half GLBs with separate unmixed cells and mixing layer.')
  parser.add_argument('--align-exhaust', action='store_true', default=None,
                      help='With --full, place radial panel edges at the reported mass fractions including --minimum-exhaust.')
  parser.add_argument('--mixing-resolution', nargs=2, type=int, metavar=('RINGS', 'STATIONS'),
                      help='With --full and a radial mixing profile, change the mixed rings and requested tail stations.')
  parser.add_argument('--pressure-tolerance', type=float, metavar='FRACTION',
                      help='With --full, require the relative pressure departure in every ring to stay at or below this limit.')
  parser.add_argument('--persistence-cells', type=int, metavar='COUNT',
                      help='With --full, require this many consecutive complete cycles inside the pressure limit.')
  parser.add_argument('--pressure-budget', nargs=2, type=int, metavar=('CELLS', 'STEPS'),
                      help='With --full, set the numerical cycle and step limits without changing the decay rule.')
  parser.add_argument('--pressure-grids', nargs='+', type=int, metavar='RINGS',
                      help='With --full, replace the input pressure grids. Retain the first grid and use the rest for checks.')
  parser.add_argument('--pressure-checks', action='store_true', default=None,
                      help='With --full, add missing pressure trials at 32 to 256 rings and half the step at 192 rings.')
  parser.add_argument('--fine-pressure-checks', action='store_true', default=None,
                      help='With --full, include the standard pressure checks plus 384 and 512 rings.')
  parser.add_argument('--extended-pressure-checks', action='store_true', default=None,
                      help='With --full, include the standard and fine checks plus a 1024-ring pressure trial.')
  parser.add_argument('--mixed-start', nargs=2, type=float, metavar=('HANDOFF_D', 'BUFFER_D'),
                      help='With --full, resolve the entrance after a supersonic or choked exit. Supply handoff and buffer lengths in exit diameters.')
  parser.add_argument('--sonic-start', type=float, metavar='DROP',
                      help='With --full and an underexpanded convergent nozzle, use a short expansion (log density drop 0.001 to 0.004).')
  parser.add_argument('--velocity-deficit', action='store_true', default=None,
                      help='With --full, explore faster following air at a pressure-matched subsonic outlet. '
                           'Uses shear alone and excludes background turbulence.')
  parser.add_argument('--minimum-bend-radii', type=float, metavar='NUMBER',
                      help='With --full and a subsonic outlet in wind, prescribe a minimum bend in upstream plume radii (>1).')
  parser.add_argument('--angular-expansion', action='store_true', default=None,
                      help='With --full in thin air or vacuum, vary properties radially and apply the density target on the axis.')
  parser.add_argument('--where', nargs=3, action='append', metavar=('QUANTITY', 'OP', 'VALUE'),
                      help='With --full, measure and draw matching gas. Repeat for an intersection. '
                           'OP is gt, ge, lt or le. Quantities include '+', '.join(QUANTITIES)+'.')
  parser.add_argument('--selection-glb', action='store_true', default=None,
                      help='With --full and --where, export one closed GLB solid for each connected pocket, if any.')
  parser.add_argument('--minimum-exhaust', type=float, metavar='FRACTION',
                      help='With --full, limit both meshes to gas at or above this local exhaust mass fraction in (0, 1].')
  parser.add_argument('--channel', default=None, help='Optional preview field. For --full color GLBs by temperature (default), pressure, density, mach, speed or exhaust.')
  parser.add_argument('--time-s', type=getRangeLimitedType(float), help='Snapshot time in seconds (default 0, unavailable with --washed, --train or --full).')
  parser.add_argument('--no-preview', action='store_true', help='Skip the tube PNG or offline HTML preview.')
  args = parser.parse_args(argv)

  if args.mode != 'full':
    for key in ('nozzle_family', 'area_ratio', 'throat_area', 'lip_angle', 'altitude_km', 'ambient_pressure', 'ambient_temperature',
                'wind_from', 'vehicle_speed', 'air_velocity', 'nozzle_velocity', 'crosswind', 'coflow', 'counterflow', 'allow_turn', 'total_pressure', 'total_temperature',
                'free_density_ratio', 'angular_expansion', 'minimum_bend_radii', 'velocity_deficit', 'sonic_start', 'mixed_start', 'split_regions', 'align_exhaust',
                'pressure_budget', 'pressure_grids', 'pressure_checks', 'fine_pressure_checks', 'extended_pressure_checks', 'pressure_tolerance', 'persistence_cells',
                'mixing_resolution', 'gamma', 'mixing_limits', 'where', 'selection_glb', 'summary', 'compare_still'):
      if getattr(args, key) is not None:
        parser.error(f'--{key.replace("_", "-")} requires --full')
      ####
    ####
  ####
  if args.exit_diameter is not None and (args.mode != 'full' or not isfinite(args.exit_diameter) or args.exit_diameter <= 0):
    parser.error('--exit-diameter requires --full and a finite positive diameter in metres')
  ####
  if args.selection_glb and not args.where:
    parser.error('--selection-glb requires --where')
  ####
  if args.minimum_exhaust is not None and (args.mode != 'full' or not 0 < args.minimum_exhaust <= 1):
    parser.error('--minimum-exhaust requires --full and a mass fraction in (0, 1]')
  ####
  if args.sample_sr is not None and args.mode != 'full':
    parser.error('--sample-sr requires --full')
  ####
  if args.sample_xr is not None and args.mode not in ('partition', 'train'):
    parser.error('--sample-xr requires --partition or --train')
  ####
  if args.sample_xyz is not None and args.mode not in ('partition', 'washed', 'train', 'full'):
    parser.error('--sample-xyz requires --partition or --washed or --train or --full')
  ####
  if args.mode in ('washed', 'train', 'full') and args.time_s is not None:
    parser.error(f'--{args.mode} uses a steady case and does not support --time-s')
  ####
  time_s = 0.0 if args.time_s is None else args.time_s
  if args.mode is not None:
    if args.mode == 'full' and args.maximum_section_count is not None:
      parser.error('--maximum-section-count is a tube option and cannot be used with --full')
    ####
    if args.mode != 'full' and any(value is not None for value in (args.maximum_section_count, args.ring_segments, args.channel)):
      parser.error(f'--maximum-section-count, --ring-segments and --channel are tube options and cannot be used with --{args.mode}')
    ####
    try:
      paths = _export_zones(args, time_s)
    except (ArithmeticError, OSError, ProviderError, ValueError) as error:
      parser.error(str(error))
    ####
    if args.summary:
      if args.compare_still:
        print('Still air')
        print(sizing_summary(json.loads((args.output_dir/'visual_still.json').read_bytes())))
        print('\nRequested wind')
      ####
      data = args.output_dir/'visual_full.json'
      print(sizing_summary(json.loads(data.read_bytes())))
    ####
    for path in paths:
      print(path)
    ####
    return 0
  ####

  ring_segments = args.ring_segments or 24
  definition = load_straight_visual_definition(args.config)
  result = evaluate_visual_definition(
    definition,
    maximum_section_count=args.maximum_section_count,
    requested_channels=(args.channel,) if args.channel else (),
    time_s=time_s,
  )
  mesh = build_sectioned_tube_mesh(result, radial_segments=ring_segments)
  output_dir: Path = args.output_dir
  with stage_exports(output_dir) as staging:
    outputs = (
      write_visual_result_json(result, staging / 'visual_result.json'),
      write_visual_mesh_json(mesh, staging / 'visual_mesh.json'),
      write_visual_obj(mesh, staging / 'visual_mesh.obj'),
    )
    if not args.no_preview:
      outputs += (render_visual_preview(result, staging / 'visual_preview.png', channel=args.channel, radial_segments=ring_segments),)
    ####
  ####
  for output in outputs:
    print(output_dir / output.name)
  ####
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
